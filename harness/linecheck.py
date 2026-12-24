"""Faults in a written passage that code can see without a model, each with the note the writer gets
when asked again. A bare second try repeats the mistake; a weak model fixes what it is told.

Only plain faults are here (a wrong language, a repeated sentence, markup): each is a reason to ask
again. Matters of taste stay with `stylehits` and are never a reason."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Sequence

from .repetition import sentences, trigrams, words

_RU_LETTERS = re.compile(r"[а-яіїєґ'’ʼ]*[ыэъё][а-яыэъёіїєґ]*", re.IGNORECASE)
# words that exist in Russian and not in Ukrainian
_RU_WORDS = frozenset(
    "что чего чтобы если только ничего никто нету сейчас конечно хорошо меня тебя его ее когда почему "
    "очень можно нужно как или еще тоже здесь всегда никогда сегодня человек говорит сказал "
    "спроси спросив спросила даже щас нельзя знаешь делать понял смотри почти вот сюда туда значит "
    "сказала хочет хочешь вообще кажется лучше больше меньше после который которая которые".split())
_MIXED = re.compile(r"\w*(?:[а-яіїєґ][a-z]|[a-z][а-яіїєґ])\w*", re.IGNORECASE)
_LATIN = re.compile(r"[A-Za-z]{3,}")
_MARKUP = re.compile(r"```|\*\*|^#{1,4}\s|^\s*[-*•]\s+\S.*\n\s*[-*•]\s", re.MULTILINE)
NEAR = 0.6  # this share of a passage's word triples in one earlier passage: the same thing again


@dataclass(frozen=True)
class Fault:
    kind: str
    what: str
    fix: str


_DENIAL = re.compile(r"\bне\s+(?:знаю|відаю|бачи[вл]а?|чу[вл]а?|пам['’ʼ]ятаю|моя\s+справа)\b", re.IGNORECASE)


def claims(text: str) -> str:
    """The part of a line that can hold a claim about the world: without its questions, its one-
    and two-word sentences («Двадцять.», «Ну ні.») and "I do not know" / "I saw nothing". "" when
    nothing is left to check."""
    parts = re.split(r"(?<=[.!?…])\s+", text.strip())
    return " ".join(p for p in parts if "?" not in p[-3:] and len(words(p)) > 2
                    and not _DENIAL.search(p))


def dashes(text: str) -> str:
    """A hyphen used as a dialogue dash, as the books write it."""
    return re.sub(r"(?<=\s)-(?=\s)", "—", re.sub(r"(?m)^\s*-\s*(?=\S)", "— ", text))


def _norm(s: str) -> str:
    return " ".join(words(s))


def faults(text: str, earlier: Sequence[str] = (), *, allowed: str = "",
           language: str | None = "Ukrainian") -> list[Fault]:
    """`earlier`: what the reader has already seen (lines, narration, the player's own words).
    `allowed`: text whose Latin words may be used (what the player wrote, names)."""
    out: list[Fault] = []
    if (language or "").strip().lower() == "ukrainian":
        ru = [m.group() for m in _RU_LETTERS.finditer(text)]
        ru += [w for w in words(text) if w in _RU_WORDS]
        if ru:
            some = ", ".join(dict.fromkeys(ru[:4]))
            out.append(Fault("russian", some, f"These words are Russian: {some}. Write it in "
                                              "Ukrainian, every word."))
        low = allowed.lower()
        odd = [m.group() for m in _MIXED.finditer(text)]
        odd += [w for w in _LATIN.findall(text) if w.lower() not in low and w not in " ".join(odd)]
        if odd:
            some = ", ".join(dict.fromkeys(odd[:4]))
            out.append(Fault("latin", some, f"Not Ukrainian: {some}. Write only in Ukrainian "
                                            "letters and words."))
    if _MARKUP.search(text):
        out.append(Fault("markup", "", "No markup, no lists, no headings: plain text only."))
    seen = [f" {_norm(t)} " for t in earlier]
    for s in dict.fromkeys(sentences(text)):
        n = _norm(s)
        if len(n.split()) >= 4 and (any(f" {n} " in t for t in seen)
                                    or [_norm(x) for x in sentences(text)].count(n) > 1):
            out.append(Fault("echo", s, f"This has been said already: «{s.strip()}» Say something "
                                        "else."))
            break
    else:
        mine = set(trigrams(words(text)))
        if len(mine) >= 4 and any(len(mine & set(trigrams(words(t)))) / len(mine) >= NEAR
                                  for t in earlier):
            out.append(Fault("echo", "", "This repeats what was said before in almost the same "
                                         "words. Say something else."))
    return out
