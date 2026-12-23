"""Names are knowledge (task 14).

A character knows another's name only through a channel: introduced, told, overheard, their own
life or canon. Until then everyone else is referred to by what can be observed (the profile's
`appearance`, a short phrase), the same phrase every time, so the model can tell people apart.

Learning a name is an event (`NAME_LEARNED`, cause = the utterance it came from), so it has a
source like any fact and a rollback removes it with the line it came from. The registry is
derived from the log; nothing is stored beside it.

Only characters that have an appearance are "hidden": a profile without one is known by name to
everyone (tests, minimal setups).
"""
from __future__ import annotations

import re
from typing import Collection, Iterable, Mapping

from .eventlog import EventLog
from .glossary import ENDINGS, Glossary
from .models import NAME_LEARNED, CharacterProfile, Event, Scene

FALLBACK_LABEL = "незнайомець"
# How a character came to know the name.
OWN, ACQUAINTED, INTRODUCED, TOLD, OVERHEARD, CANON, PLAYER_SAID = (
    "own", "acquainted", "introduced", "told", "overheard", "canon", "player")
# How a model writes the player character into an English record: the engine's own id/word for him
# ("the player", "Player asks", "nods to player"). Other players (a lute player, a dice game) stay.
_PLAYER_REF = re.compile(
    r"\b[Tt]he [Pp]layer(?:[ -][Cc]haracter)?(?![\w-])(?! of (?:the |a )?(?:lute|flute|fiddle|harp|pipe|drum))"
    r"|\b[Pp]layer [Cc]haracter(?![\w-])"
    r"|(?:^|(?<=[.!?] ))Player(?![\w-])"
    r"|(?:(?<=\bto )|(?<=\bfrom )|(?<=\bwith )|(?<=\bat )|(?<=\bfor )|(?<=\bby )|(?<=\bof )|(?<=\babout ))"
    r"player(?![\w-])")


def name_player(text: str, name: str) -> str:
    """A record's text with "the player" written as `name`. What a reader does not know of that
    name is still replaced by the appearance when the record is rendered (`Names.mask`)."""
    return _PLAYER_REF.sub(lambda _m: name, text) if name and text else text


_END = "(?:" + "|".join((*ENDINGS, "о")) + ")"  # "о": the vocative of names in -а (Ельзо!)


_SOFT_END = "(?:" + "|".join((*ENDINGS, "о", "ь", "й", "еві")) + ")"
_APOSTROPHE = re.compile("['’ʼ‘`]")


# near-spellings of a name a model writes: a soft sign or an apostrophe lost or added («Зоска» for
# «Зоська»), or г for ґ
_SOFT = str.maketrans("", "", "ь'’ʼ")
_DATIVE = {"к": "ц", "г": "з", "х": "с"}  # Зоська -> Зосьці, Ольга -> Ользі
_CAPITAL = re.compile(r"(?<![\w'’ʼ-])[А-ЯҐЄІЇ][\w'’ʼ]*")


def _fold(word: str) -> str:
    return word.lower().translate(_SOFT).replace("ґ", "г")


def _opens_sentence(text: str, at: int) -> bool:
    before = text[:at].rstrip(" \t\"«»“”„(—–-")
    return not before or before[-1] in ".!?…:\n"


def _stem(name: str, glossary: Glossary | None) -> str:
    if glossary is not None:
        for e in glossary.entries:
            if e.canonical.lower() == name.lower():
                return e.base
    if len(name) > 3 and name[-1].lower() in "ая" and " " not in name:
        return name[:-1]
    return name


class Names:
    def __init__(self, log: EventLog, profiles: Mapping[str, CharacterProfile],
                 glossary: Glossary | None = None) -> None:
        self.log, self.profiles, self.glossary = log, profiles, glossary
        self._patterns: dict[tuple[str, str], re.Pattern[str]] = {}

    # -- who is hidden, how they are called -------------------------------------------------
    def hidden(self, cid: str) -> bool:
        p = self.profiles.get(cid)
        return bool(p and p.appearance.strip())

    def label(self, cid: str) -> str:
        p = self.profiles.get(cid)
        return (p.appearance.strip() if p else "") or FALLBACK_LABEL

    def real(self, cid: str) -> str:
        p = self.profiles.get(cid)
        return p.name if p else cid

    def _pattern(self, cid: str) -> re.Pattern[str]:
        """Matches the name in any Ukrainian case (stem plus an ending), not inside a longer word."""
        name = self.real(cid)
        pat = self._patterns.get((cid, name))
        if pat is None:
            parts = [self._word(w) for w in name.split()] or [re.escape(name)]
            pat = re.compile(r"(?<!\w)" + r"\s+".join(parts) + r"(?!\w)", re.IGNORECASE)
            self._patterns[(cid, name)] = pat
        return pat

    def _word(self, word: str) -> str:
        """One word of a name in any case, with any apostrophe."""
        stem, end = _stem(word, self.glossary), _END
        if stem == word and len(word) > 3 and word[-1].lower() in "ьйо":
            # Василь -> Василя, Андрій -> Андрія, Марко -> Марка
            stem, end = word[:-1], _SOFT_END
        out = re.escape(stem) + end
        if word.lower().endswith(("ка", "га", "ха")) and len(stem) > 2:
            out = f"(?:{out}|{re.escape(stem[:-1] + _DATIVE[stem[-1].lower()])}і)"
        return _APOSTROPHE.sub(lambda _m: _APOSTROPHE.pattern, out)

    def _is_name(self, cid: str, found: str) -> bool:
        """A match of `_pattern` in written prose is the name only when some word of it is
        capitalised («сержант Ґрім»): «марка» on the table is a coin, not Марко. A profile name
        written in lower case («корчмар») has no such mark."""
        cap = lambda t: any(w[:1].isupper() for w in t.split())  # noqa: E731
        return cap(found) or not cap(self.real(cid))

    def _find(self, cid: str, text: str) -> "re.Match[str] | None":
        return next((m for m in self._pattern(cid).finditer(text)
                     if self._is_name(cid, m.group(0))), None)

    def _write(self, cid: str, text: str, with_: str) -> str:
        return self._pattern(cid).sub(
            lambda m: with_ if self._is_name(cid, m.group(0)) else m.group(0), text)

    def mentions(self, text: str, among: Iterable[str] | None = None, *,
                 typed: bool = False) -> list[str]:
        """Ids of the hidden characters whose name occurs in `text`, in order of first mention.
        `typed`: the player's own typing, where a name may lack its capital letter."""
        ids = [c for c in (among if among is not None else self.profiles) if self.hidden(c)]
        hits = []
        for c in ids:
            m = self._pattern(c).search(text) if typed else self._find(c, text)
            if m:
                hits.append((m.start(), c))
        return [c for _, c in sorted(hits)]

    def named_in(self, text: str) -> list[str]:
        """Ids of every character (hidden or not) whose name occurs in `text`."""
        return [c for c in self.profiles if self._pattern(c).search(text)]

    def canonical(self, text: str) -> tuple[str, list[tuple[str, str]]]:
        """`text` with near-spellings of any character's name written the one way the profile
        writes it, and the (name, form) pairs replaced. Only capitalised words, only names of four
        letters and more; a word that is any character's own name is never touched, and г for ґ
        only inside a sentence («Грім» opening one is thunder)."""
        stems: dict[str, set[tuple[str, str]]] = {}  # folded -> {(stem, full name)}
        right: set[str] = set()
        for p in list(self.profiles.values()):  # a worker thread may read while one is admitted
            for w in p.name.split():
                if w[:1].isupper():
                    stem = _stem(w, self.glossary)
                    right |= {w.lower(), stem.lower()}
                    if len(_fold(stem)) >= 4:
                        stems.setdefault(_fold(stem), set()).add((stem, p.name))
        found: list[tuple[str, str]] = []
        endings = sorted((*ENDINGS, "о"), key=len, reverse=True)

        def sub(m: "re.Match[str]") -> str:
            word = m.group(0)
            low = word.lower()
            splits = [(word[: len(word) - len(e)], word[len(word) - len(e):])
                      for e in endings if low.endswith(e)]
            if low in right or any(x.lower() in right for x, _ in splits):
                return word
            for x, end in splits:
                hit = stems.get(_fold(x), set())
                if len({s.lower() for s, _ in hit}) != 1:
                    continue
                stem, name = min(hit)
                if end and stem.lower().rstrip("ь") == x.lower():
                    continue  # «Лорєля» is how «Лорєль» declines
                only_g = x.lower().translate(_SOFT) != stem.lower().translate(_SOFT)
                if only_g and _opens_sentence(text, m.start()):
                    continue
                found.append((name, word))
                return stem + end
            return word

        return (_CAPITAL.sub(sub, text) if stems else text), found

    # -- the registry -----------------------------------------------------------------------
    def events(self, viewer: str | None = None) -> list[Event]:
        return [e for e in self.log.active([NAME_LEARNED])
                if viewer is None or e.payload["viewer"] == viewer]

    def known_map(self, viewer: str, before: int | None = None) -> dict[str, Event]:
        """subject -> the event in which `viewer` learned the name (first one). `before`: only
        events with a smaller id (what was known when an earlier event happened)."""
        out: dict[str, Event] = {}
        for e in self.events(viewer):
            if before is None or e.id < before:
                out.setdefault(e.payload["subject"], e)
        return out

    def knows(self, viewer: str, subject: str, before: int | None = None) -> bool:
        if viewer == subject or not self.hidden(subject):
            return True
        return subject in self.known_map(viewer, before)

    def learn(self, viewer: str, subject: str, *, how: str, scene: Scene,
              source: str | None = None, cause_id: int | None = None, note: str = "") -> Event | None:
        """Record that `viewer` learned the name of `subject`. None when it was known already."""
        if self.knows(viewer, subject):
            return None
        return self.log.append(
            NAME_LEARNED, game_time=scene.time, location=scene.location,
            participants=[viewer], witnesses=[], notability=0.2, cause_id=cause_id,
            payload={"viewer": viewer, "subject": subject, "how": how, "source": source,
                     "text": note or f"{self.real(viewer)} learned the name {self.real(subject)}"})

    def acquaint(self, a: str, b: str, scene: Scene, *, how: str = ACQUAINTED,
                 mutual: bool = True) -> None:
        """Setup: `a` knows `b` by name (and the other way round when `mutual`): prior
        acquaintance, own life or canon."""
        self.learn(a, b, how=how, scene=scene)
        if mutual:
            self.learn(b, a, how=how, scene=scene)

    # -- rendering --------------------------------------------------------------------------
    def ref(self, viewer: str | None, cid: str, before: int | None = None) -> str:
        """How `viewer` refers to `cid`: the name if they know it, else the appearance. viewer
        None: the omniscient view (code, judges), always the real name."""
        if viewer is None or self.knows(viewer, cid, before):
            return self.real(cid)
        return self.label(cid)

    def describe(self, cid: str) -> str:
        """For code-side judges and listers: the real name with the appearance."""
        return f"{self.real(cid)} ({self.label(cid)})" if self.hidden(cid) else self.real(cid)

    def known_set(self, viewer: str) -> frozenset[str]:
        """Ids whose name `viewer` knows, read now (a worker thread must not touch the database,
        so the engine takes this snapshot on the main thread)."""
        return frozenset(self.known_map(viewer))

    def unknown_mentioned(self, viewer: str, text: str, also_heard: str = "",
                          known: frozenset[str] | None = None) -> list[str]:
        """Hidden characters whose name occurs in `text` although `viewer` does not know it.
        A name that occurs in `also_heard` (words the viewer has just heard) counts as heard.
        `known`: a snapshot from `known_set` (default: read the registry now)."""
        known = self.known_set(viewer) if known is None else known
        return [c for c in self.mentions(text)
                if c != viewer and c not in known
                and not (also_heard and self._pattern(c).search(also_heard))]

    def mask(self, viewer: str | None, text: str, before: int | None = None,
             known: frozenset[str] | None = None, *, typed: Collection[str] = ()) -> str:
        """`text` with the names `viewer` does not know replaced by their appearance. `typed`:
        characters whose name counts without its capital letter too (the player's own typing)."""
        if viewer is None or not text:
            return text
        known = frozenset(self.known_map(viewer, before)) if known is None else known
        for c in self.profiles:
            if self.hidden(c) and c != viewer and c not in known:
                text = (self._pattern(c).sub(lambda _m: self.label(c), text) if c in typed
                        else self._write(c, text, self.label(c)))
        return text

    def named(self, cid: str, text: str) -> bool:
        """Does `text` name `cid`: the name as a word of its own, in any case form."""
        return self._find(cid, text) is not None

    def replace(self, cid: str, text: str, with_: str) -> str:
        """`text` with every form of `cid`'s name written as `with_`."""
        return self._write(cid, text, with_)

    def known_ids(self, viewer: str | None) -> list[str]:
        """Characters whose real name `viewer` may see."""
        return [c for c in self.profiles if viewer is None or self.knows(viewer, c)]
