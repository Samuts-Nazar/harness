"""Typed judgments: yes/no, choice, score. No text generation.

Backends behind one interface (`Judge.ask`, which takes a *batch* of questions about one state):
- `DecisionJudge` — a hosted decision model (Jev, pplx-decider, d1-ultra; one schema) via
  OpenRouter `POST /api/v1/systemone`, with retry and backoff on HTTP 429 and 5xx.
  `JevJudge` is the old name of the same class.
- `LLMJudge`    — a cheap allowed LLM answering the same questions as JSON.
- `EscalatingJudge` — Jev first; if its probability is below the threshold the same question goes
  to the LLM and the LLM's answer is used. Tags in `direct_tags` (relationship magnitude) skip Jev.
- `FallbackJudge` — tries a backup judge when the primary raises `JudgeError`.
- `FakeJudge` / `StubJudge` — deterministic, for tests and the offline demo.
`LoggingJudge` records every judgment for the debug view.
"""
from __future__ import annotations

import json
import math
import re
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterator, Mapping, Sequence

import httpx

from . import trace
from .policy import DEFAULT_JUDGE_FIRST, Spend, check_decision_model
from .providers import Provider, ProviderError
from .retry import send_with_retry

YES_NO, CHOICE, SCORE = "yes_no", "choice", "score"
ESCALATE_BELOW = 0.8
# nothing in the text decides these, so no reason is asked for
TASTE_TAGS = frozenset({"director_shape", "director_also", "outcome_reason"})
DIRECT_TAGS = frozenset({"relationship_magnitude"})  # Jev was weak here: LLM directly
DECISION_URL = "https://openrouter.ai/api/v1/systemone"
JEV_URL = DECISION_URL  # old name


class JudgeError(RuntimeError):
    pass


@dataclass(frozen=True)
class Question:
    kind: str
    text: str
    options: Mapping[str, str] = field(default_factory=dict)  # choice: option -> description
    lo: float = 0.0  # score: value of the first legend entry
    legend: tuple[str, ...] = ()  # score: labels, evenly spaced from lo
    tag: str = ""  # what the question is for ("salience", "unknown_claim", ...)
    # for a small model held to a schema (LLMJudge._ask_held); other judges ignore both
    lead: str = ""  # what to write down before the answer, instead of "what decides it"
    quote: bool = False  # choice: answer with the option's description, not with its key


@dataclass(frozen=True)
class Judgment:
    answer: bool | str | float
    probabilities: dict[str, float] = field(default_factory=dict)
    probability: float = 1.0  # probability of the answer itself
    escalated: bool = False
    backend: str = ""


def yes_no_q(text: str, tag: str = "", *, lead: str = "") -> Question:
    return Question(YES_NO, text, tag=tag, lead=lead)


def choice_q(text: str, options: Mapping[str, str] | Sequence[str], tag: str = "", *,
             lead: str = "", quote: bool = False) -> Question:
    opts = dict(options) if isinstance(options, Mapping) else {o: o for o in options}
    return Question(CHOICE, text, options=opts, tag=tag, lead=lead, quote=quote)


def score_q(text: str, lo: float = 0.0, hi: float = 1.0, legend: Sequence[str] = (),
            tag: str = "") -> Question:
    if not legend:
        n = int(hi - lo) + 1
        legend = tuple(str(int(lo) + i) for i in range(max(n, 2)))
    return Question(SCORE, text, lo=lo, legend=tuple(legend), tag=tag)


class Judge:
    """Interface. Subclasses implement `ask`; the single-question helpers are built on it."""

    def ask(self, state: Sequence[str], questions: Mapping[str, Question]) -> dict[str, Judgment]:
        raise NotImplementedError

    def yes_no(self, question: str, context: str = "", *, tag: str = "") -> Judgment:
        return self.ask([context] if context else [], {"q": yes_no_q(question, tag)})["q"]

    def choice(self, question: str, options: Mapping[str, str] | Sequence[str], context: str = "",
               *, tag: str = "") -> Judgment:
        return self.ask([context] if context else [], {"q": choice_q(question, options, tag)})["q"]

    def score(self, question: str, context: str = "", lo: float = 0.0, hi: float = 1.0, *,
              tag: str = "") -> Judgment:
        return self.ask([context] if context else [], {"q": score_q(question, lo, hi, tag=tag)})["q"]


# -- Jev --------------------------------------------------------------------------------------
def _jev_question(q: Question) -> dict[str, Any]:
    if q.kind == YES_NO:
        return {"type": "noul", "instructions": q.text}
    if q.kind == CHOICE:
        return {"type": "choice", "criteria": dict(q.options), "instructions": q.text}
    return {"type": "score", "criteria": list(q.legend), "instructions": q.text}


def _jev_judgment(q: Question, a: Mapping[str, Any], backend: str = "jev") -> Judgment:
    try:
        if q.kind == YES_NO:
            p = float(a["noul"])
            if not 0.0 <= p <= 1.0:
                raise ValueError("probability out of range")
            return Judgment(p >= 0.5, {"yes": p, "no": 1 - p}, max(p, 1 - p), backend=backend)
        probs = {k: float(v) for k, v in (a.get("probabilities") or {}).items()}
        if q.kind == CHOICE:
            ch = a["choice"]
            if ch not in q.options:
                raise ValueError(f"{ch!r} is not an option")
            return Judgment(ch, probs, probs.get(ch, 1.0), backend=backend)
        return Judgment(q.lo + float(a["score"]), probs, max(probs.values(), default=1.0),
                        backend=backend)
    except (KeyError, TypeError, ValueError, AttributeError) as e:
        raise JudgeError(f"unexpected Jev answer {a!r}: {e}") from e


class DecisionJudge(Judge):
    """Generic client for the hosted decision models (Jev, pplx-decider, d1-ultra).
    Several questions about the same state go out as ONE call. HTTP 429 and 5xx are retried
    with exponential backoff; what still fails raises `JudgeError`."""

    def __init__(self, api_key: str, model: str = DEFAULT_JUDGE_FIRST, *,
                 client: httpx.Client | None = None, url: str = DECISION_URL,
                 timeout: float = 60.0, spend: Spend | None = None, retries: int = 4,
                 backoff: float = 1.0, sleep: Callable[[float], None] = time.sleep) -> None:
        check_decision_model(model)
        self.model, self.url = model, url
        self.spend = spend or Spend()
        self._headers = {"Authorization": f"Bearer {api_key.strip()}"}
        self._client = client or httpx.Client(timeout=timeout)
        self.retries, self.backoff, self._sleep = retries, backoff, sleep
        self.calls = 0

    def ask(self, state: Sequence[str], questions: Mapping[str, Question]) -> dict[str, Judgment]:
        body = {
            "model": self.model,
            "state": list(state) or ["(no additional context)"],
            "questions": {n: _jev_question(q) for n, q in questions.items()},
        }
        self.calls += 1
        self.spend.check()
        try:
            r = send_with_retry(
                lambda: self._client.post(self.url, headers=self._headers, json=body),
                retries=self.retries, base=self.backoff, sleep=self._sleep)
            r.raise_for_status()
            j = r.json()
            self.spend.add(j.get("usage"))
            trace.note_answer(j)
            answers = j["answers"]
        except (httpx.HTTPError, KeyError, TypeError, AttributeError, ValueError) as e:
            raise JudgeError(f"{self.model} call failed: {e}") from e
        try:
            return {n: _jev_judgment(q, answers[n], self.model) for n, q in questions.items()}
        except (KeyError, TypeError, IndexError) as e:
            raise JudgeError(f"{self.model} answer missing {e}") from e


JevJudge = DecisionJudge  # old name, same class


class FallbackJudge(Judge):
    """The primary judge; if it raises `JudgeError`, the backup answers instead."""

    def __init__(self, primary: Judge, backup: Judge, on_fallback: Callable[[str], None] | None
                 = None) -> None:
        self.primary, self.backup, self.on_fallback = primary, backup, on_fallback

    def ask(self, state: Sequence[str], questions: Mapping[str, Question]) -> dict[str, Judgment]:
        try:
            return self.primary.ask(state, questions)
        except JudgeError as e:
            if self.on_fallback:
                self.on_fallback(str(e))
            return self.backup.ask(state, questions)


# -- LLM --------------------------------------------------------------------------------------
class LLMJudge(Judge):
    """A cheap allowed LLM answering typed questions as JSON (one call per batch)."""

    SYSTEM = "You are a module of a game engine that makes narrow judgments. Answer JSON only."
    # a local model pretty-prints its JSON: on one line it writes about a third of the tokens
    COMPACT = " Write the JSON on one line, without spaces or line breaks."

    def __init__(self, provider: Provider, model: str, fallback_model: str | None = None, *,
                 compact: bool = False) -> None:
        """`compact`: ask for one-line JSON (the local stack: output tokens are its cost)."""
        self.provider, self.model, self.fallback_model = provider, model, fallback_model
        self.compact = compact
        self.system = self.SYSTEM + (self.COMPACT if compact else "")

    def _held(self) -> bool:
        """The form for a small local model whose provider takes a schema: for each question the
        thing that decides it, then the answer, and no probabilities (a small model invents them,
        and they were most of its output). On the 60 labelled judgments of `experiments/bakeoff`
        Gemma 4 E4B got 45 right in the old form, 45 with the bare answer, 51 with this one."""
        return self.compact and bool(getattr(self.provider, "schemas", False))

    def _ask_held(self, state: Sequence[str], questions: Mapping[str, Question]
                  ) -> dict[str, Judgment]:
        props: dict[str, Any] = {}
        qs = []
        for n, q in questions.items():
            if q.lead or q.tag not in TASTE_TAGS:
                props[f"{n} because"] = {"type": "string", "maxLength": 120}
            because = f'\n  first "{n} because": {q.lead}' if q.lead else ""
            if q.kind == YES_NO:
                props[n] = {"type": "string", "enum": ["yes", "no"]}
                qs.append(f"[{n}] {q.text}{because}\n  answer: yes or no")
            elif q.kind == CHOICE:
                props[n] = {"type": "string",
                            "enum": list(dict.fromkeys(q.options.values()) if q.quote else q.options)}
                qs.append(f"[{n}] {q.text}{because}\n  then \"{n}\", one of:\n" + "\n".join(
                    f"  - {v}" if q.quote else f"  {k}: {v}" for k, v in q.options.items()))
            else:
                marks = [f"{q.lo + i:g}" for i in range(len(q.legend))]
                props[n] = {"type": "string", "enum": marks}
                qs.append(f"[{n}] {q.text}\n" + "\n".join(
                    f"  {m}: {lab}" for m, lab in zip(marks, q.legend)))
        schema = {"type": "object", "properties": props, "required": list(props),
                  "additionalProperties": False}
        raw = self.provider.complete(self.model, [  # type: ignore[call-arg]
            {"role": "system", "content": self.system},
            {"role": "user", "content": "\n".join(state) + "\n\nQuestions:\n" + "\n".join(qs)
             + '\n\nReply with one JSON object. For each question first "<question name> because", when '
               'there is such a key: what the question tells you to write there, else the one thing in '
               'the text above that decides it, at most 12 words; then "<question name>": the answer '
               'that follows from it.'}],
            schema=schema)
        m = re.search(r"\{.*\}", raw, re.DOTALL)
        data = json.loads(m.group(0)) if m else {}
        out = {}
        for n, q in questions.items():
            a = data[n]
            if q.quote:  # the text back to its key
                a = next(k for k, v in q.options.items() if v == a)
            out[n] = self._parse(q, a if isinstance(a, dict) else {"answer": a})
        return out

    def _complete(self, messages: list[dict[str, str]]) -> str:
        try:
            return self.provider.complete(self.model, messages)
        except ProviderError as e:
            if not self.fallback_model:
                raise JudgeError(f"LLM judge call failed: {e}") from e
            try:
                return self.provider.complete(self.fallback_model, messages)
            except ProviderError as e2:
                raise JudgeError(f"LLM judge call failed: {e2}") from e2

    @staticmethod
    def _spec(q: Question) -> str:
        if q.kind == YES_NO:
            return (f'{q.text}\n  answer: {{"answer": "yes"|"no", "p_yes": 0..1}} '
                    '(p_yes is the probability that the answer is YES: above 0.5 only if "yes")')
        if q.kind == CHOICE:
            opts = "; ".join(f"{k}: {v}" for k, v in q.options.items())
            return (f'{q.text}\n  options: {opts}\n  answer: {{"answer": <option>, '
                    '"probabilities": {<option>: 0..1}}')
        legend = "; ".join(f"{q.lo + i:g} = {lab}" for i, lab in enumerate(q.legend))
        return f'{q.text}\n  scale: {legend}\n  answer: {{"answer": <number from the scale>}}'

    def ask(self, state: Sequence[str], questions: Mapping[str, Question]) -> dict[str, Judgment]:
        if self._held():
            try:
                return self._ask_held(state, questions)
            except (ProviderError, TypeError, KeyError, ValueError, AttributeError, StopIteration):
                pass  # the long form below asks again and reads looser answers
        qs = "\n".join(f"[{n}] {self._spec(q)}" for n, q in questions.items())
        prompt = (
            "State:\n" + "\n".join(f"- {s}" for s in state) + "\n\nQuestions:\n" + qs +
            '\n\nReply with one JSON object: {"<question name>": <its answer object>, ...}'
        )
        raw = ""
        for attempt in range(2):  # one retry with a stricter instruction, like a strict matcher
            raw = self._complete(
                [{"role": "system", "content": self.system},
                 {"role": "user", "content": prompt + (
                     "\nJSON object only: no prose, no code fences, every question "
                     "name present." if attempt else "")}])
            m = re.search(r"\{.*\}", raw, re.DOTALL)
            try:
                data = self._keyed(json.loads(m.group(0)) if m else None, questions)
                return {n: self._parse(q, data[n]) for n, q in questions.items()}
            except (TypeError, KeyError, ValueError, AttributeError):
                continue
        raise JudgeError(f"unparseable LLM judgment: {raw[:200]!r}")

    @staticmethod
    def _keyed(data: Any, questions: Mapping[str, Question]) -> dict[str, Any]:
        """The answers by question name. Smaller local models key an answer by the question's
        text instead of its name ("[q] ..." too), or, for a single question, reply with the bare
        answer object or under any one key."""
        def norm(k: str) -> str:
            return re.sub(r"\s+", " ", str(k).strip().strip("[]").strip()).casefold()

        if len(questions) == 1 and isinstance(data, dict) and "answer" in data:
            return {next(iter(questions)): data}
        got = {norm(k): v for k, v in data.items()}
        out: dict[str, Any] = {}
        for n, q in questions.items():
            for k in (norm(n), norm(q.text), norm(f"[{n}] {q.text}")):
                if k in got:
                    out[n] = got[k]
                    break
        if len(questions) == 1 and not out and len(got) == 1:
            out[next(iter(questions))] = next(iter(got.values()))
        return out

    @staticmethod
    def _parse(q: Question, a: Mapping[str, Any]) -> Judgment:
        if q.kind == YES_NO:
            word = str(a["answer"]).strip().casefold()
            yes = word.startswith(("y", "true", "так"))
            if not yes and not word.startswith(("n", "false", "ні")) or word.startswith("none"):
                raise ValueError(f"{a['answer']!r} is neither yes nor no")
            p = a.get("p_yes")
            if not isinstance(p, (int, float)) or not 0.0 <= p <= 1.0:  # also NaN
                p = 1.0 if yes else 0.0
            if (p >= 0.5) != yes:  # the model gave its confidence in the answer, not P(yes)
                p = 1 - p
            return Judgment(yes, {"yes": p, "no": 1 - p}, p if yes else 1 - p, backend="llm")
        if q.kind == CHOICE:
            ch = a["answer"]
            if ch not in q.options:
                raise ValueError(f"{ch!r} is not an option")
            probs = {k: float(v) for k, v in (a.get("probabilities") or {}).items()}
            return Judgment(ch, probs, probs.get(ch, 1.0), backend="llm")
        v = float(a["answer"])
        if math.isnan(v):
            raise ValueError("score is not a number")
        return Judgment(min(max(v, q.lo), q.lo + len(q.legend) - 1), backend="llm")


# -- escalation -------------------------------------------------------------------------------
class EscalatingJudge(Judge):
    def __init__(self, primary: Judge, fallback: Judge, *, threshold: float = ESCALATE_BELOW,
                 direct_tags: frozenset[str] = DIRECT_TAGS) -> None:
        self.primary, self.fallback = primary, fallback
        self.threshold, self.direct_tags = threshold, direct_tags

    def ask(self, state: Sequence[str], questions: Mapping[str, Question]) -> dict[str, Judgment]:
        out: dict[str, Judgment] = {}
        direct = {n: q for n, q in questions.items() if q.tag in self.direct_tags}
        first = {n: q for n, q in questions.items() if n not in direct}
        redo = dict(direct)
        jev_answers: dict[str, Judgment] = {}
        if first:
            try:
                jev_answers = self.primary.ask(state, first)
            except JudgeError:
                redo.update(first)  # primary down: everything goes to the LLM
            for n, j in jev_answers.items():
                if j.probability < self.threshold:
                    redo[n] = first[n]
                else:
                    out[n] = j
        if redo:
            cause = ""
            t0 = trace.now()
            try:
                answers = self.fallback.ask(state, redo)
            except JudgeError as e:
                answers, cause = {}, f" (LLM: {e})"
            trace.note(escalation_s=round(trace.now() - t0, 3))
            for n, j in answers.items():
                out[n] = Judgment(j.answer, j.probabilities, j.probability, True, j.backend)
            for n in redo:
                if n not in out:  # LLM failed too: keep Jev's low-confidence answer if any
                    if n not in jev_answers:
                        raise JudgeError(f"no backend could answer {n!r}{cause}")
                    out[n] = jev_answers[n]
        return out


# -- log --------------------------------------------------------------------------------------
class JudgmentLog:
    """Every judgment: question, answer, probability, escalated or not. For the debug view.

    Thread-safe. A worker thread can `capture()` its judgments into a private buffer; the caller
    then `extend`s the log with the buffers in a fixed order, so the log does not depend on timing."""

    def __init__(self, path: Path | None = None) -> None:
        self.entries: list[dict[str, Any]] = []
        self.spans: list[dict[str, Any]] = []  # one per batch asked: when and how long (trace.py)
        self.path = path
        self._lock = threading.Lock()
        self._local = threading.local()

    @contextmanager
    def capture(self) -> Iterator[list[dict[str, Any]]]:
        buf: list[dict[str, Any]] = []
        self._local.buf = buf
        try:
            yield buf
        finally:
            self._local.buf = None

    def record(self, tag: str, question: str, j: Judgment) -> None:
        e = {"tag": tag, "question": question, "answer": j.answer,
             "probability": round(j.probability, 4), "escalated": j.escalated,
             "backend": j.backend}
        buf = getattr(self._local, "buf", None)
        if buf is not None:
            buf.append(e)
        else:
            self.extend([e])

    def extend(self, entries: Sequence[dict[str, Any]]) -> None:
        with self._lock:
            self.entries.extend(entries)
            if self.path is not None and entries:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                with self.path.open("a", encoding="utf-8") as f:
                    for e in entries:
                        f.write(json.dumps(e, ensure_ascii=False) + "\n")


def _timed_ask(inner: Judge, state: Sequence[str], questions: Mapping[str, Question],
               spans: list[dict[str, Any]]) -> dict[str, Judgment]:
    t0 = trace.now()
    with trace.collect() as seen:
        try:
            return inner.ask(state, questions)
        finally:  # a judgment that failed took its time too
            spans.append({  # list.append is atomic: workers may ask at once
                "tags": sorted({q.tag or n for n, q in questions.items()}), "t0": t0,
                "t1": trace.now(), "chars_in": sum(len(str(s)) for s in state), **seen})


class TimedJudge(Judge):
    """Only the time of each batch goes to `spans`: for judgments asked beside the engine's log
    (the canon guard, a character's canon background)."""

    def __init__(self, inner: Judge, spans: list[dict[str, Any]]) -> None:
        self.inner, self.spans = inner, spans

    def ask(self, state: Sequence[str], questions: Mapping[str, Question]) -> dict[str, Judgment]:
        return _timed_ask(self.inner, state, questions, self.spans)


class LoggingJudge(Judge):
    def __init__(self, inner: Judge, log: JudgmentLog) -> None:
        self.inner, self.log = inner, log

    def ask(self, state: Sequence[str], questions: Mapping[str, Question]) -> dict[str, Judgment]:
        out = _timed_ask(self.inner, state, questions, self.log.spans)
        for n, j in out.items():
            self.log.record(questions[n].tag or n, questions[n].text, j)
        return out


# -- fakes ------------------------------------------------------------------------------------
Rule = Callable[[Question, Sequence[str]], Any]


class FakeJudge(Judge):
    """Deterministic. `rules` maps a tag to a fixed answer or a callable(question, state).
    Unlisted tags: no / first option / lowest score. Every ask is recorded in `asked`."""

    def __init__(self, rules: Mapping[str, Any] | None = None, *, yes: bool = False) -> None:
        self.rules = dict(rules or {})
        self.yes = yes
        self.asked: list[tuple[Sequence[str], dict[str, Question]]] = []

    def ask(self, state: Sequence[str], questions: Mapping[str, Question]) -> dict[str, Judgment]:
        self.asked.append((list(state), dict(questions)))
        out: dict[str, Judgment] = {}
        for n, q in questions.items():
            rule = self.rules.get(q.tag)
            if callable(rule):
                rule = rule(q, state)
            if isinstance(rule, list):  # scripted sequence: one answer per question, last repeats
                rule = rule.pop(0) if len(rule) > 1 else rule[0]
            out[n] = self._make(q, rule)
        return out

    def _make(self, q: Question, a: Any) -> Judgment:
        if q.kind == YES_NO:
            yes = self.yes if a is None else bool(a)
            return Judgment(yes, {"yes": float(yes), "no": float(not yes)}, 1.0, backend="fake")
        if q.kind == CHOICE:
            opts = list(q.options)
            ans = opts[0] if a is None else a
            return Judgment(ans, {o: float(o == ans) for o in opts}, 1.0, backend="fake")
        hi = q.lo + len(q.legend) - 1
        return Judgment((q.lo + hi) / 2 if a is None else float(a), backend="fake")


def fake_next_floor(q: Question, state: Sequence[str]) -> str:
    """Offline exchange director: the first NPC takes the first step, then the floor goes back
    to the player (one line per turn, never a monologue to the cap)."""
    from .director import EXCHANGE_HEADER, PLAYER_FLOOR  # director imports this module

    if any(str(x).startswith(EXCHANGE_HEADER) for x in state):
        return PLAYER_FLOOR
    return next(iter(q.options))


def fake_needs_narration(q: Question, state: Sequence[str]) -> bool:
    """Offline: narrate the first turn of a scene (nothing said or done yet), then usually not."""
    recent = [x for x in state if str(x).startswith("Recent:")]
    return not recent or len(str(recent[0]).splitlines()) <= 2  # header + the player's own line


def default_fake_judge() -> FakeJudge:
    """Offline default: no leaks, no speech, not salient, neutral attitudes; in a living
    exchange one NPC line, then the player."""
    return FakeJudge({"attitude_direction": "neutral", "relationship_magnitude": 0,
                      "director_next": fake_next_floor,
                      "director_narration": fake_needs_narration})


class StubJudge(FakeJudge):
    """Old name: answers yes (or no) to everything, first option, midpoint."""

    def __init__(self, yes: bool = True) -> None:
        super().__init__(yes=yes)
