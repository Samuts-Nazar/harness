"""Characters the narration brings into a scene (living dialogue, task 9).

The narrator may write a person into the scene who is not a scene character (in the Vizima pilot
it wrote Ґеральт into «Під Лисом»). Such a person could never speak and the director could never
pick them. After the narrator, before delivery, `SceneCast.review` finds the people the
narration shows present who are not in the scene (one cheap list call; the model only lists, code
decides) and decides for each:

- someone already in the scene: nothing to do. Found by name, or by appearance in code (the label
  itself, or every distinctive word of it: `_same_look`), and else, for a mention that would become
  a passer-by while other people are present, by a typed choice in the same batched judgment
  (the narrator may describe a present person in other words: «жінка в чорно-білій сукні» is the
  sorceress already here, not a new woman);
- a known character who is not here: walking in from nearby (`scene.outside`) is fine; else the
  world says where they are (`where`), and elsewhere means drift; no information: a typed
  plausibility judgment;
- a canon person: the canon calendar (`CastSource.whereabouts`) says where they are at this time;
  elsewhere means drift; no canon event near this time: a typed plausibility judgment;
- anyone else is an invented passer-by: a generated NPC (harness/npcgen.py) whose label is how
  the narration showed them; at most `MAX_PASSERS_BY` in a scene, and a group («кілька
  возіїв») is never admitted (notes `scene_cast_cap`, `scene_cast_group_skipped`).

Drift rejects the narration with a note for the narrator; the others are admitted by the engine
(`Engine.enter_scene`), so they can speak and the director can choose them. A person is shown by
appearance until the player character learns the name (harness/names.py).

The world-specific part (the canon store, the map) comes in through `CastSource` and the
`where`/`here` callbacks; this module knows no world.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Callable, Protocol

from .judge import JudgeError, choice_q, yes_no_q
from .models import PLAYER, format_time

if TYPE_CHECKING:
    from .pipeline import Engine

HERE, ELSEWHERE, UNKNOWN = "here", "elsewhere", "unknown"
MAX_PEOPLE = 4  # a narration that brings in more is listed only this far
NEW_PERSON, SAME_TAG = "new", "cast_same_person"
MAX_PASSERS_BY = 3  # invented passers-by admitted into one scene at most (the cast must not swell)
# a mention of several people («кілька возіїв», «двоє наймитів», «гурт прочан») is a crowd, not a
# person who could speak: not admitted
_GROUP = re.compile(
    r"\b(?:кілька|декілька|кількоро|кількох|багато|двоє|троє|четверо|п'ятеро|п’ятеро|шестеро|"
    r"група|групк\w*|гурт\w*|натовп\w*|юрб\w*|ватаг\w*|компані\w*|люди|людей|"
    r"several|some|group|crowd|band|people|two|three|four)\b", re.IGNORECASE)


def is_group(mention: str) -> bool:
    """A mention of several people, not one person."""
    return bool(_GROUP.search(mention))

LIST_PROMPT = """Below is a passage of narration from a role-playing game, and the people who are in the scene now.

In the scene now: {present}
Location: {location}

Narration:
{narration}

List every OTHER person the narration shows physically present at this place right now (seen, heard or acting here). Not the people listed above, not anyone only mentioned, remembered, talked about or imagined, not animals.
One person per line: the name exactly as the narration writes it if it names them, otherwise a short description of how they look, in the narration's language (for example: худий хлопчик-посильний). Nothing else on the line.
If there is nobody else, answer: none"""


@dataclass(frozen=True)
class Whereabouts:
    """Where a person is at a time: HERE (the scene's place), ELSEWHERE (with a reason, for the
    narrator's note) or UNKNOWN (nothing says)."""
    status: str
    reason: str = ""


class CastSource(Protocol):
    """Canon people for `SceneCast` (harness/canon/play.py `CanonCast` is the real one)."""

    def identify(self, mention: str) -> str | None: ...       # canon person entity, or None
    def cid(self, entity: str) -> str: ...                    # the engine character id
    def whereabouts(self, entity: str, t: int, here_place: str | None,
                    here_name: str) -> Whereabouts: ...       # t: campaign minutes
    def describe(self, entity: str) -> str: ...               # who they are, for a judgment
    def admit(self, eng: "Engine", entity: str) -> str: ...   # create the character, return id


@dataclass
class Admission:
    """One person to bring into the scene. kind: "known" (cid set), "canon" (entity set) or
    "passer_by" (label set; sex from the judgment)."""
    kind: str
    mention: str
    cid: str | None = None
    entity: str | None = None
    label: str = ""
    sex: str | None = None


@dataclass
class Review:
    """`reject`: why the narration is drift (the note for the narrator), None if it stands.
    `admit`: who may come into the scene (only when it stands, or when the absent people are
    removed from it as a last resort). `absent`: the mentions (as the narration
    wrote them) of the people who cannot be here."""
    reject: str | None = None
    admit: list[Admission] = field(default_factory=list)
    people: list[str] = field(default_factory=list)
    absent: list[str] = field(default_factory=list)


def parse_people(raw: str, limit: int = MAX_PEOPLE) -> list[str]:
    """The lister's lines: bullets, numbers and a trailing "(...)" removed; "none" means none."""
    out: list[str] = []
    for line in raw.splitlines():
        line = re.sub(r"^\s*(?:[-*•]|\d+[.)])\s*", "", line).strip().strip('"«»').strip()
        line = re.sub(r"\s*\([^)]*\)\s*$", "", line).strip()
        if not line or line.lower().rstrip(".") in ("none", "немає", "нікого", "-"):
            continue
        if line not in out:
            out.append(line)
    return out[:limit]


def _words(text: str) -> list[str]:
    return [w for w in re.findall(r"\w+", text.lower()) if len(w) >= 3]


def _same_word(a: str, b: str) -> bool:
    """Whole words, allowing an inflected ending (сивий / сивого)."""
    if a == b:
        return True
    n = 0
    for x, y in zip(a, b):
        if x != y:
            break
        n += 1
    return n >= 3 and n >= min(len(a), len(b)) - 2


# Words that say what kind of person someone is, not which one: two different priestesses are both
# «жриця», two women both «жінка». They never identify a present person by appearance.
_GENERIC = ("жінка", "жінки", "жінку", "жінкою", "чоловік", "дівчина", "дівчинка", "хлопець",
            "хлопчик", "парубок", "юнак", "дитина", "людина", "старий", "стара", "літній", "літня",
            "молодий", "молода", "жриця", "жрець", "черниця", "корчмар", "торговка", "торговець",
            "селянин", "селянка", "незнайомець", "незнайомка", "пані", "панна", "вбранні",
            "сукні", "одязі", "woman", "man", "girl", "boy", "priestess", "priest", "old", "young")


def _generic(w: str) -> bool:
    return any(_same_word(w, g) for g in _GENERIC)


def _same_look(mention: str, label: str) -> bool:
    """The mention describes the person with this appearance label: the mention is the label (word
    for word, inflection allowed), or the label has at least two distinctive words (not a
    generic kind-of-person word: «жінка», «жриця», «стара»…) and every one of them occurs in the
    mention. «молода жриця в білому» is not «огрядна літня жриця в білому»; a bare «сивий» is not
    «кремезний сивий корчмар». A paraphrase is left to the typed judgment."""
    lw, mw = _words(label), _words(mention)
    if not lw or not mw:
        return False
    if len(lw) == len(mw) and all(_same_word(a, b) for a, b in zip(lw, mw)):
        return True
    dist = [w for w in lw if not _generic(w)]
    return len(dist) >= 2 and all(any(_same_word(w, m) for m in mw) for w in dist)


_SENTENCE = re.compile(r"[^.!?…\n]*(?:[.!?…]+[»\"]?|\n|$)")


def _mention_pattern(mention: str) -> re.Pattern[str]:
    """A mention in any inflected form: each word by its stem, whole words, in order."""
    parts = []
    for w in re.findall(r"\w+", mention):
        stem = w[:-2] if len(w) > 5 else (w[:-1] if len(w) > 3 else w)
        parts.append(re.escape(stem) + r"\w*")
    return re.compile(r"(?<!\w)" + r"\W+(?:\w+\W+){0,2}?".join(parts) + r"(?!\w)", re.IGNORECASE)


def remove_people(text: str, mentions: list[str]) -> tuple[str, list[str]]:
    """`text` without the sentences that mention any of these people; and the removed sentences.
    The last resort when every draft put someone here who cannot be here."""
    pats = [_mention_pattern(m) for m in mentions if re.search(r"\w", m)]
    kept: list[str] = []
    removed: list[str] = []
    for para in text.split("\n"):
        out = []
        for sent in _SENTENCE.findall(para):
            if not sent.strip():
                continue
            (removed if any(p.search(sent) for p in pats) else out).append(sent.strip())
        kept.append(" ".join(out))
    return re.sub(r"\n{3,}", "\n\n", "\n".join(kept)).strip(), removed


class SceneCast:
    """`source`: canon people (None: no canon). `culture`: the npcgen culture of passers-by.
    `where(cid)`: the world's place id of a character who is not here (None: unknown);
    `here()`: the world's place id of the scene."""

    def __init__(self, source: CastSource | None = None, *, culture: str,
                 where: Callable[[str], str | None] | None = None,
                 here: Callable[[], str | None] | None = None) -> None:
        self.source, self.culture, self.where, self.here = source, culture, where, here
        self._walkins = 0

    # -- finding the people ------------------------------------------------------------------
    def messages(self, eng: "Engine", narration: str) -> list[dict[str, str]]:
        sc = eng.scene
        present = "; ".join(eng.names.describe(c) + (" (the player character)" if c == PLAYER
                                                      else "") for c in sc.present)
        return [{"role": "user", "content": LIST_PROMPT.format(
            present=present or "nobody", location=sc.location, narration=narration)}]

    def _in_scene(self, eng: "Engine", mention: str) -> bool:
        for c in eng.scene.present:
            if eng.names._pattern(c).search(mention) or (
                    eng.names.hidden(c) and _same_look(mention, eng.names.label(c))):
                return True
            if mention.strip().lower() == eng.names.real(c).lower():
                return True
        return False

    def _profile_of(self, eng: "Engine", mention: str) -> str | None:
        """A known character (not in the scene) the mention names or matches by appearance."""
        for c in eng.profiles:
            if c == PLAYER or c in eng.scene.present:
                continue
            if eng.names._pattern(c).search(mention) or (
                    eng.names.hidden(c) and _same_look(mention, eng.names.label(c))):
                return c
        return None

    # -- the review --------------------------------------------------------------------------
    def review(self, eng: "Engine", narration: str) -> Review:
        """Main thread (reads the log and the world). One list call, then at most one batched
        judgment for the people nothing else decides."""
        try:
            raw = eng._complete("extractor", self.messages(eng, narration))
        except Exception as e:  # noqa: BLE001 - no list: the narration stands as before
            eng._note("scene_cast_unavailable", error=str(e)[:200])
            return Review()
        people = [p for p in parse_people(raw) if not self._in_scene(eng, p)]
        rv = Review(people=people)
        sc = eng.scene
        drift: list[str] = []
        ask: dict[str, Any] = {}
        pending: dict[str, Admission] = {}
        for i, m in enumerate(people):
            entity = self.source.identify(m) if self.source is not None else None
            cid = self.source.cid(entity) if entity is not None else self._profile_of(eng, m)
            if cid is not None and cid in sc.present:
                continue
            known = cid is not None and cid in eng.profiles
            if known and cid in eng.dead():  # the narrator is not told why: the player may not know
                drift.append(f"{eng.names.real(cid)} is not here")
                rv.absent.append(m)
                continue
            if known and cid in sc.outside:  # nearby: walks in
                rv.admit.append(Admission("known", m, cid=cid))
                continue
            if entity is not None:  # a canon person: the canon calendar decides
                assert self.source is not None
                w = self.source.whereabouts(entity, sc.time,
                                            self.here() if self.here is not None else None,
                                            sc.location)
                adm = Admission("canon", m, cid=cid, entity=entity)
                if w.status == HERE:
                    rv.admit.append(adm)
                elif w.status == ELSEWHERE:
                    drift.append(f"{m}: {w.reason or 'canon puts this person elsewhere now'}")
                    rv.absent.append(m)
                else:
                    about = self.source.describe(entity) + (f"; {w.reason}" if w.reason else "")
                    ask[f"p{i}"] = self._plausible_q(m, about, eng)
                    pending[f"p{i}"] = adm
                continue
            if known:  # a character of the campaign: the world says where they are
                assert cid is not None
                name = eng.names.real(cid)
                place = self.where(cid) if self.where is not None else None
                here = self.here() if self.here is not None else None
                if place is not None and here is not None:
                    if place == here:
                        rv.admit.append(Admission("known", m, cid=cid))
                    else:
                        drift.append(f"{name} is at {place} now, not here")
                        rv.absent.append(m)
                    continue
                about = eng.ctx.describe(cid) + (
                    f"; last known place: {place}" if place is not None else
                    "; where they are now is not known")
                ask[f"p{i}"] = self._plausible_q(name, about, eng)
                pending[f"p{i}"] = Admission("known", m, cid=cid)
                continue
            if is_group(m):
                eng._note("scene_cast_group_skipped", mention=m)
                continue
            walkins = sum(1 for c in sc.present if c.startswith("npc_walkin")) + sum(
                1 for a in rv.admit if a.kind == "passer_by")
            if walkins >= MAX_PASSERS_BY:
                eng._note("scene_cast_cap", mention=m, cap=MAX_PASSERS_BY)
                continue
            adm = Admission("passer_by", m, label=m)
            others = {c: eng.names.describe(c) for c in sc.present if c != PLAYER}
            if others:  # an unnamed mention may be a present person seen another way
                ask[f"here{i}"] = choice_q(
                    f"The narration shows a person described as «{m}». Is that one of the people "
                    "already in the scene (listed with their names and how they look), seen or "
                    "described in other words, or someone else?",
                    {NEW_PERSON: "someone else, not one of them", **others}, tag=SAME_TAG)
                pending[f"here{i}"] = adm
            ask[f"sex{i}"] = choice_q(f"Is the person described as «{m}» a man or a woman?",
                                    {"m": "a man or a boy", "f": "a woman or a girl"},
                                    tag="cast_sex")
            pending[f"sex{i}"] = adm
            rv.admit.append(adm)
        if ask:
            try:
                # the facts, the place and the time, not the draft under review (it would prime
                # the answer): what is known of each person is in their question
                got = eng.judge.ask([eng.ctx._scene_header(sc)], ask)
            except JudgeError as e:
                eng._note("scene_cast_judge_unavailable", error=str(e)[:200])
                got = {}
            for k, adm in pending.items():
                j = got.get(k)
                if k.startswith("here"):
                    if j is not None and str(j.answer) != NEW_PERSON:
                        # a person who is here already: no walk-in
                        rv.admit = [a for a in rv.admit if a is not adm]
                        eng._note("scene_cast_same_person", mention=adm.mention,
                                  character=str(j.answer))
                elif k.startswith("sex"):
                    adm.sex = str(j.answer) if j is not None else None
                elif j is not None and j.answer:
                    rv.admit.append(adm)
                else:  # implausible, or no verdict: the narration may not place them here
                    rv.absent.append(adm.mention)
                    drift.append(f"{adm.mention} would not plausibly be here now"
                                 + ("" if j is not None else " (could not be checked)"))
        if drift:
            rv.reject = ("Your last draft brought into the scene people who cannot be here now: "
                         + "; ".join(drift) + ". Rewrite it without them; they are not at "
                         f"{sc.location}.")
        return rv

    def _plausible_q(self, who: str, about: str, eng: "Engine") -> Any:
        return yes_no_q(
            f"Could {who} plausibly be at {eng.scene.location} at {format_time(eng.scene.time)}, "
            f"given who they are ({about}) and what is known of where they are? Answer no if "
            "they would be elsewhere or have no reason to be here.", tag="cast_plausible")

    # -- admission ---------------------------------------------------------------------------
    def character_for(self, eng: "Engine", adm: Admission) -> str:
        """The engine character for an admission (created for canon people and passers-by)."""
        if adm.kind == "known":
            assert adm.cid is not None
            return adm.cid
        if adm.kind == "canon":
            assert self.source is not None and adm.entity is not None
            return self.source.admit(eng, adm.entity)
        while True:
            self._walkins += 1
            slot = f"walkin{self._walkins}"
            if f"npc_{slot}" not in eng.profiles:
                break
        spec = eng.fresh_npc(slot, self.culture,
                             **({"sex": adm.sex} if adm.sex in ("m", "f") else {}))
        prof = eng.add_npc(spec, description=f"Came into {eng.scene.location} during play.",
                           appearance=adm.label)
        return prof.id

