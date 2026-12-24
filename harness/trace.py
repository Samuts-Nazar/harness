"""Where the time of a turn goes: small per-call notes and the breakdown built from them.

Code that makes a model call opens `collect()`; the layers below it (provider, retry, escalating
judge) add what only they know with `note` and `add`: the serving provider, tokens, cached tokens,
retries. A call runs in one thread from top to bottom, so a thread-local box is enough. Outside
`collect()` the notes go nowhere.

Everything here is numbers, model names and fixed labels: never prompt or reply text."""
from __future__ import annotations

import threading
import time
from contextlib import contextmanager
from typing import Any, Iterator, Mapping, Sequence

_tl = threading.local()


@contextmanager
def collect() -> Iterator[dict[str, Any]]:
    """Notes made in this thread inside the block land in the yielded dict."""
    before = getattr(_tl, "box", None)
    _tl.box = box = {}  # type: ignore[var-annotated]
    try:
        yield box
    finally:
        _tl.box = before


def note(**info: Any) -> None:
    box = getattr(_tl, "box", None)
    if box is not None:
        box.update(info)


def add(key: str, n: float) -> None:
    box = getattr(_tl, "box", None)
    if box is not None:
        box[key] = round(box.get(key, 0) + n, 6)


def note_answer(answer: Mapping[str, Any]) -> None:
    """The bookkeeping fields of an OpenRouter answer. Never raises: a call that worked must not
    fail because of its statistics."""
    if isinstance(answer.get("provider"), str):
        note(provider=answer["provider"])
    u = answer.get("usage")
    if not isinstance(u, dict):
        return
    det = u.get("prompt_tokens_details")
    for key, v in (("tokens_in", u.get("prompt_tokens")), ("tokens_out", u.get("completion_tokens")),
                   ("cached", det.get("cached_tokens") if isinstance(det, dict) else None),
                   ("usd", u.get("cost"))):
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            add(key, v)


class TimedEmbedder:
    """An embedder whose calls are timed into `spans` (the canon search before a narration)."""

    def __init__(self, inner: Any, spans: list[dict[str, Any]]) -> None:
        self.inner, self.spans, self.model = inner, spans, inner.model

    def __getattr__(self, name: str) -> Any:
        return getattr(self.inner, name)

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        t0 = now()
        try:
            return self.inner.embed(texts)
        finally:
            self.spans.append({"tags": ["embedding"], "t0": t0, "t1": now(),
                               "chars_in": sum(len(t) for t in texts)})


# -- prompt sections -------------------------------------------------------------------------
# The opening words of a prompt section (harness/context.py) -> its short label. Only these labels
# are ever stored, so no text of the game can get into the timing file.
SECTIONS = (
    ("What you know:", "knows"), ("Campaign state:", "campaign_facts"),
    ("Relevant canon:", "canon"), ("Your own condition:", "own_state"),
    ("Character state:", "state"), ("Location:", "scene"),
    ("You have just noticed:", "noticed"), ("How you feel about it:", "attitudes"),
    ("What you have already said", "already_said"), ("Points you have already made", "already_said"),
    ("Things you meant to say", "intents"), ("Recent conversation:", "dialogue"),
    ("Recent events:", "dialogue"), ("The player has pointed out", "corrections"),
    ("Your standing toward", "standing"), ("The player does/says:", "input"),
)


def sections(messages: Sequence[Mapping[str, str]]) -> dict[str, int]:
    """Characters per section of a prompt. What has no known heading (a portrait, book
    examples, the closing instruction) is `other`."""
    out: dict[str, int] = {}
    for m in messages:
        if m.get("role") == "system":
            out["system"] = out.get("system", 0) + len(m["content"])
            continue
        for part in m["content"].split("\n\n"):
            label = next((lab for head, lab in SECTIONS if part.startswith(head)), "other")
            out[label] = out.get(label, 0) + len(part)
    return out


# -- the breakdown of a turn -----------------------------------------------------------------
def before_first_word(spans: Sequence[Mapping[str, Any]], first_word: float,
                      waited: float = 0.0) -> dict[str, float]:
    """Seconds per stage that the first word really waited for. Calls overlap, so their lengths
    do not add up; this walks back from the first word: the call that ended last before that
    moment, then the one that ended last before its start, and so on. What no call explains is
    `engine`; `waited`: the wait for the bookkeeping of the turn before (`previous_turn`).
    `spans`: dicts with `stage`, `start` and `end`, in seconds from the start of the turn."""
    out: dict[str, float] = {}

    def put(stage: str, s: float) -> None:
        if s > 0:
            out[stage] = out.get(stage, 0.0) + s

    floor = min(max(waited, 0.0), first_word)
    t = first_word
    left = [s for s in spans if s["end"] > s["start"] and s["end"] > floor]
    while t > floor:
        done = [s for s in left if s["end"] <= t]
        if not done:
            break
        last = max(done, key=lambda s: (s["end"], s["start"]))
        left.remove(last)
        put("engine", t - last["end"])
        start = max(last["start"], floor)
        put(last["stage"], last["end"] - start)
        t = start
    put("engine", t - floor)
    put("previous_turn", floor)
    return {k: round(v, 3) for k, v in out.items()}


def now() -> float:
    return time.monotonic()
