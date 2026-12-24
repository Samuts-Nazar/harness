"""Where the waiting comes from: one line of numbers per turn, and a report over them.

    python -m app.timings [campaign name or folder] [--last N]

The game writes `campaigns/<name>/timings.jsonl` by itself after every turn: seconds, sizes, token
counts, model and provider names. No text of the game is in it. With no argument the report reads
the current campaign. It makes no model calls and changes nothing."""
from __future__ import annotations

import argparse
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median
from typing import Any, Mapping, Sequence

from harness import trace

from .campaigns import CAMPAIGNS

FILE = "timings.jsonl"
# calls the player never waits for: made after the text, or beside the turn
BESIDE = frozenset({"assistant", "translator", "extractor"})
# engine notes that mean a text or an answer was thrown away, asked again or not available
TROUBLE = re.compile(r"rejected|regenerated|discarded|timeout|fallback|unavailable|failed|malformed|"
                     r"lowest_suspicion|unparsed")
STAGE_UA = {
    "previous_turn": "дописування попереднього ходу", "narrator": "оповідач", "npc": "репліки персонажів",
    "judge": "судження", "embedding": "пошук у каноні", "engine": "сам код",
    "director: actions": "список дій з оповіді", "reader": "читач", "manner notes": "нотатки про манеру",
}
SECTION_UA = {
    "knows": "що знає персонаж", "campaign_facts": "факти гри для оповідача", "canon": "канон",
    "dialogue": "недавня розмова", "other": "портрет, приклади й вказівки", "system": "правила",
    "already_said": "що вже сказав", "intents": "що збирався сказати", "state": "стан персонажів",
    "own_state": "власний стан", "attitudes": "ставлення", "scene": "сцена", "input": "ввід гравця",
    "noticed": "щойно помічене", "corrections": "виправлення гравця", "standing": "стосунок до гравця",
}
_KEEP = ("model", "provider", "chars_in", "chars_out", "tokens_in", "tokens_out", "cached",
         "retries", "retry_wait_s", "escalation_s", "tags", "sections")


def _stage(role: str) -> str:
    return role.split(":")[0] if role.startswith("npc") else role


def row(calls: Sequence[Mapping[str, Any]], spans: Sequence[Mapping[str, Any]],
        notes: Sequence[Mapping[str, Any]], *, t0: float, first_word: float | None,
        fast_s: float | None, waited: float, failed: bool, usd: float) -> dict[str, Any]:
    """The turn's line. `calls`: the recorder's; `spans`: the judgments'. Times become seconds
    from the start of the turn; a character's name in a role is dropped."""
    out: list[dict[str, Any]] = []
    for c in calls:
        out.append({"stage": _stage(str(c["role"])), "start": round(c["t0"] - t0, 3),
                    "end": round(c["t1"] - t0, 3), **{k: c[k] for k in _KEEP if k in c}})
    for s in spans:
        out.append({"stage": "embedding" if s["tags"] == ["embedding"] else "judge",
                    "start": round(s["t0"] - t0, 3), "end": round(s["t1"] - t0, 3),
                    **{k: s[k] for k in _KEEP if k in s}})
    out.sort(key=lambda s: (s["start"], s["end"]))
    ahead = [s for s in out if s["stage"] not in BESIDE]
    return {
        "first_word_s": first_word, "text_ready_s": fast_s, "waited_s": waited,
        "failed": failed, "usd": round(usd, 6),
        "before_first_word": (trace.before_first_word(ahead, first_word, waited)
                              if first_word is not None else {}),
        "trouble": dict(Counter(str(n["kind"]) for n in notes if TROUBLE.search(str(n["kind"])))),
        "calls": out,
    }


def append(folder: Path, line: Mapping[str, Any]) -> None:
    with (Path(folder) / FILE).open("a", encoding="utf-8") as f:
        f.write(json.dumps(line, ensure_ascii=False) + "\n")


def load(folder: Path) -> list[dict[str, Any]]:
    out = []
    for text in (Path(folder) / FILE).read_text(encoding="utf-8").splitlines():
        try:
            got = json.loads(text)
        except ValueError:  # a line cut off by a crash
            continue
        if isinstance(got, dict) and isinstance(got.get("calls"), list):
            out.append(got)
    return out


def _worst(xs: Sequence[float]) -> str:
    return f"типово {median(xs):.1f} с, найдовше {max(xs):.1f} с"


def report(rows: Sequence[Mapping[str, Any]]) -> str:
    """The report in Ukrainian, plain text."""
    ok = [r for r in rows if not r["failed"]]
    timed = [r for r in ok if r.get("first_word_s") is not None]
    out = [f"Ходів: {len(rows)}, з них не вдалося: {len(rows) - len(ok)}. "
           f"Витрачено за ходи: {sum(r['usd'] for r in rows):.4f} USD."]
    if not timed:
        return "\n".join([*out, "Немає жодного ходу з текстом, рахувати нічого."])
    out += ["", f"Перше слово: {_worst([r['first_word_s'] for r in timed])}."]
    total = sum(r["first_word_s"] for r in timed)
    by: dict[str, float] = defaultdict(float)
    for r in timed:
        for k, v in r["before_first_word"].items():
            by[k] += v
    if total > 0:
        out.append("На що йшов час до першого слова (у середньому за хід):")
        for k, v in sorted(by.items(), key=lambda t: -t[1]):
            if v / total >= 0.005:
                out.append(f"  {STAGE_UA.get(k, k)}: {v / len(timed):.1f} с ({100 * v / total:.0f}%)")

    speed: dict[tuple[str, str, str], list[float]] = defaultdict(list)
    retries, retry_wait, tokens, cached, esc = 0, 0.0, 0, 0, []
    judged = 0
    for r in rows:
        for c in r["calls"]:
            retries += int(c.get("retries", 0))
            retry_wait += c.get("retry_wait_s", 0.0)
            tokens += int(c.get("tokens_in", 0))
            cached += int(c.get("cached", 0))
            if c["stage"] == "judge" and "tags" in c:
                judged += 1
                if "escalation_s" in c:
                    esc.append(c["escalation_s"])
            if c["stage"] not in BESIDE and "model" in c:
                speed[c["stage"], c["model"], c.get("provider", "?")].append(c["end"] - c["start"])
    if speed:
        out += ["", "Швидкість відповіді (роль, модель, хто її запускав):"]
        for (stage, model, prov), xs in sorted(speed.items()):
            out.append(f"  {STAGE_UA.get(stage, stage)}, {model}, {prov}: {len(xs)} разів, {_worst(xs)}")
    if judged:
        out.append(f"Судження: {judged} запитів, до другого судді пішло {len(esc)}"
                   + (f" ({_worst(esc)})." if esc else "."))
    out.append(f"Повторні спроби через збій мережі чи сервера: {retries}, чекали {retry_wait:.1f} с.")
    if tokens:
        out.append(f"З кешу взято {100 * cached / tokens:.0f}% вхідних токенів.")

    out += ["", "Розмір запиту, символів (перші ходи -> останні):"]
    for stage in ("narrator", "npc"):
        sized = [cs for r in ok if (cs := [c for c in r["calls"]
                                           if c["stage"] == stage and "sections" in c])]
        if not sized:
            continue
        n = max(1, min(5, len(sized) // 2))
        a = [c for cs in sized[:n] for c in cs]
        b = [c for cs in sized[-n:] for c in cs]
        out.append(f"  {STAGE_UA[stage]}: {median(c['chars_in'] for c in a):.0f} -> "
                   f"{median(c['chars_in'] for c in b):.0f}")

        def size(cs: Sequence[Mapping[str, Any]], key: str) -> float:
            return sum(c["sections"].get(key, 0) for c in cs) / len(cs)

        grown = sorted(((size(b, k) - size(a, k), k) for k in {k for c in a + b
                                                               for k in c["sections"]}), reverse=True)
        for d, k in grown[:3]:
            if d >= 100:
                out.append(f"    найбільше виріс розділ «{SECTION_UA.get(k, k)}»: +{d:.0f}")

    trouble: Counter[str] = Counter()
    for r in rows:
        trouble.update(r["trouble"])
    if trouble:
        out += ["", "Відхилене, перепитане або недоступне (назви з журналу рушія):"]
        out += [f"  {k}: {n}" for k, n in trouble.most_common()]
    if len(rows) < 20:
        out += ["", f"Ходів поки {len(rows)}. Для висновків потрібно хоча б 20."]
    return "\n".join(out)


def folder_of(name: str | None, root: Path = CAMPAIGNS) -> Path:
    if name is None:
        return root / (root / "current.txt").read_text(encoding="utf-8").strip()
    return Path(name) if (Path(name) / FILE).exists() else root / name


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m app.timings", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("campaign", nargs="?", help="name in campaigns/ or a folder (default: the current one)")
    ap.add_argument("--last", type=int, default=0, help="only the last N turns")
    a = ap.parse_args(argv)
    try:
        folder = folder_of(a.campaign)
        rows = load(folder)
    except OSError:
        print("Вимірів ще немає. Зіграйте кілька ходів, гра запише їх сама.")
        return 1
    rows = rows[-a.last:] if a.last > 0 else rows
    print(f"{folder.name}\n\n{report(rows)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
