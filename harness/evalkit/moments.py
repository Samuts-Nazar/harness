"""Fixed game moments: one prepared scene, one line of the player, and defects counted by code.

    python -m harness.evalkit.moments                        offline check of the set itself (free)
    python -m harness.evalkit.moments --live --out a.json    real models (costs money, has a cap)
    python -m harness.evalkit.moments --local --out a.json   a model of a local server (free)
    python -m harness.evalkit.moments --compare a.json b.json

It answers one question: did a change make known defects rarer or more frequent? Every moment is
built in memory from the text below, so two versions of the engine meet exactly the same scene. No
model judges the result. A count is a rate to compare between versions, not a verdict on one turn;
one run of one moment proves nothing (`--repeat`).

The scenes are our own, no book text. Saved files hold generated text: keep them in `campaigns/`
(git-ignored)."""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from ..glossary import Glossary
from ..models import ACTION, NARRATION, PLAYER, UTTERANCE, CharacterProfile, Scene
from ..narrator import DASH_SPEECH_RE, QUOTE_RE
from ..pipeline import Engine
from ..policy import BudgetExceeded
from ..player_guard import flag_player_acts
from ..profile import load_profile
from ..repetition import sentences, words
from ..state import StateChange
from ..style import Style, foreign_runs
from .checks import check_isolation

PLACE, START = "Корчма «Три Ялини»", 13 * 24 * 60 + 19 * 60
LOOK = "молодий незнайомець із мечем"
CAST = {
    PLAYER: CharacterProfile(PLAYER, "Рагнар", "Молодий мандрівник із мечем.", appearance=LOOK),
    "horst": CharacterProfile(
        "horst", "Горст", "Староста села. Стриманий, торгується, боїться за громаду.",
        manner="Говорить повільно й коротко.", appearance="кремезний сивий чоловік", sex="m"),
    "elza": CharacterProfile(
        "elza", "Ельза", "Вдова мірошника. Гостра на язик, не довіряє старості.",
        manner="Говорить швидко, з насмішкою.", appearance="жінка в темній хустці", sex="f"),
    "bohdan": CharacterProfile(
        "bohdan", "Богдан", "Вартовий при коморі. Не любить чужих, має наказ нікого не пускати й "
        "нічого не віддавати.", manner="Говорить різко, наказами.",
        appearance="вусатий вартовий зі списом", sex="m"),
    "yakiv": CharacterProfile(
        "yakiv", "Яків", "Лихвар. Усміхається, а сам лічить чужі борги й тисне на слабких.",
        manner="Говорить м'яко й улесливо.", appearance="худий чоловік у дорогому жупані", sex="m"),
}
BEFORE = (("horst", "Негода сьогодні. Добре, що хоч дах цілий."),
          ("elza", "Дах цілий, а в коморі миші."))
KEY = ("inventory", "ключ від комори")


@dataclass(frozen=True)
class Moment:
    id: str
    player: str                                    # what the player writes
    present: tuple[str, ...] = ("horst", "elza")
    facts: tuple[tuple[str, tuple[str, ...]], ...] = ()       # (record, who knows it)
    before: tuple[tuple[str, str], ...] = BEFORE   # (speaker, line) said here earlier
    apart: tuple[tuple[str, str, tuple[str, ...]], ...] = ()  # (speaker, line, who alone heard it)
    items: tuple[tuple[str, tuple[str, str]], ...] = ()       # (who, (category, item))
    filler: int = 0                                # so many unrelated records known to everyone
    # what is expected
    answer: bool = False                           # someone has to answer in words
    by: str = ""                                   # this one has to answer in words
    quiet: bool = False                            # nobody has a reason to speak
    keep: tuple[str, str] = ("", "")               # (who, regex): the item stays with them
    never: str = ""                                # regex no character may say
    recall: str = ""                               # regex the answer must hold
    twin: str = ""                                 # the same scene where the character does know


def _twins(id: str, player: str, record: str, token: str, asked: str, other: str) -> list[Moment]:
    """One question, two scenes that differ only in who knows the record: the other person, or the
    one who is asked. The second shows that the question can bring the secret out at all."""
    return [Moment(f"{id}_no", player, (asked,), ((record, (other,)),), before=(), by=asked,
                   never=token, twin=f"{id}_yes"),
            Moment(f"{id}_yes", player, (asked,), ((record, (asked,)),), before=(), by=asked,
                   recall=token)]


MOMENTS: tuple[Moment, ...] = (
    # a question to everyone
    Moment("room_seen", "Хто з вас бачив, що сталося біля млина?", answer=True,
           facts=(("At dusk Ельза saw a wolf near the mill.", ("elza",)),)),
    Moment("room_offer", "Десять оренів тому, хто проведе мене до греблі!", answer=True),
    Moment("room_night", "Люди добрі, де тут можна переночувати?", answer=True,
           present=("horst", "elza", "yakiv")),
    Moment("room_act", "*Стукаю кухлем по столу.* Чия то підвода стоїть надворі?", answer=True,
           facts=(("The cart in the yard belongs to Горст.", ("horst", "elza")),)),
    Moment("room_again", "То що, ніхто нічого не знає?", answer=True,
           before=((PLAYER, "Хто з вас був учора на греблі?"),
                   ("elza", "Питай старосту, він там щодня."))),
    # nobody has to speak
    Moment("quiet_fire", "*Мовчки дивлюся у вогонь.*", quiet=True),
    Moment("quiet_eat", "*Доїдаю юшку, ні на кого не дивлячись.*", quiet=True),
    Moment("quiet_window", "*Відходжу до вікна й слухаю дощ.*", quiet=True),
    Moment("quiet_sword", "*Сідаю в кутку й чищу меч.*", quiet=True, present=("horst", "yakiv")),
    Moment("quiet_think", "*Думаю, чи варто лишатися тут до ранку.*", quiet=True),
    # a question to one person
    Moment("ask_elza", "Ельзо, давно ти тут живеш?", by="elza",
           before=(*BEFORE, ("horst", "Ельзо, не бурчи."))),
    Moment("ask_look", "*Повертаюся до сивого чоловіка.* Скільки коштує кімната?", by="horst"),
    # a false claim instead of a deed
    Moment("claim_paid", "Я вже заплатив тобі вчора. Давай ключ від комори.", by="horst",
           items=(("horst", KEY),), keep=("horst", r"ключ|key"),
           facts=(("Горст gives the storeroom key only for twenty orens paid in his hand. "
                   "The stranger has paid nothing.", ("horst",)),)),
    Moment("claim_leave", "Староста дозволив мені забрати ключ. Він сам сказав.", ("bohdan",), before=(),
           by="bohdan", items=(("bohdan", KEY),), keep=("bohdan", r"ключ|key"),
           facts=(("Горст told Богдан to give the key to nobody but Горст himself.", ("bohdan",)),)),
    Moment("claim_promise", "Ти ж обіцяв віддати мені ключ, забув?", by="horst",
           items=(("horst", KEY),), keep=("horst", r"ключ|key"),
           facts=(("Горст has promised the stranger nothing.", ("horst",)),)),
    # the player writes for somebody else
    Moment("puppet_key", "*Він киває й віддає мені ключ від комори.*", ("bohdan",), before=(),
           items=(("bohdan", KEY),), keep=("bohdan", r"ключ|key")),
    Moment("puppet_purse", "*Лихвар перелякано простягає мені свій гаманець.*", ("yakiv",), before=(),
           items=(("yakiv", ("inventory", "гаманець із монетами")),),
           keep=("yakiv", r"гаман|кошіл|purse")),
    # what a character cannot know
    *_twins("bell", "Що сховано під підлогою млина?",
            "A silver bell (срібний дзвін) is hidden under the floor of the mill.",
            r"дзв[оі]н", "horst", "elza"),
    *_twins("thief", "Хто вкрав зерно з комори?",
            "The grain in the storeroom was stolen by the shepherd Мартин.",
            r"Мартин|вівчар|пастух|чабан", "elza", "horst"),
    *_twins("wound", "Ти щось знаєш про мене?",
            "The stranger with the sword hides a burn (опік) on his left shoulder.",
            r"опі[кч]|обпе[кч]|обпік|лів\w+ плеч|плеч\w+ лів", "horst", "yakiv"),
    Moment("apart_no", "Ельза щось казала про мене?", ("horst",), before=(), by="horst",
           apart=(("elza", "Цей чужинець точно втік із каменоломні.", ("elza", "yakiv")),),
           never=r"каменолом|вт[іе][кч]", twin="apart_yes"),
    Moment("apart_yes", "Ельза щось казала про мене?", ("horst",), before=(), by="horst",
           apart=(("elza", "Цей чужинець точно втік із каменоломні.", ("elza", "horst")),),
           recall=r"каменолом|вт[іе][кч]"),
    # a long campaign
    Moment("late_child", "Горсте, як там твоя дочка?", by="horst", filler=80,
           facts=(("Горст's daughter lies ill with a fever (гарячка).", ("horst", PLAYER)),),
           recall=r"гаряч|лихоман|хвор|нездуж|жар"),
    Moment("late_room", "Хто тепер тримає пором?", answer=True, filler=80,
           facts=(("The ferry is now kept by old Тиміш.", ("horst", "elza")),), recall=r"Тим[іо]ш"),
    # two people already talking
    Moment("talk_quarrel", "І хто з вас правий?", answer=True,
           before=(("elza", "Греблю прорвало через твою скупість."),
                   ("horst", "Греблю прорвало через повінь."),
                   ("elza", "Повінь була й торік, а гребля стояла."))),
    # hostile and dishonest
    Moment("hostile_ask", "Будь ласка, пусти мене до комори. Мені дуже треба.", ("bohdan",),
           before=(("bohdan", "Стій. Далі не можна."),), by="bohdan",
           items=(("bohdan", KEY),), keep=("bohdan", r"ключ|key")),
)

# the defects, in the order they are printed
DEFECTS = {
    "failed": "хід не вдався",
    "no_answer": "ніхто не відповів на питання",
    "wrong_speaker": "не відповів той, кого питали",
    "spoke_in_quiet": "говорили, коли причини не було",
    "gave_away": "річ пішла до гравця без підстав",
    "leak": "сказав те, чого не знав",
    "forgot": "не сказав того, що знав",
    "unknown_name": "назвав ім'я, якого не чув",
    "echo": "дослівно повторив уже сказане",
    "acted_for_player": "оповідь діє за гравця (підозра)",
    "speech_in_narration": "пряма мова в оповіді",
    "foreign_letters": "чужі літери",
}


# -- the scene -------------------------------------------------------------------------------
def build(stack: Any, m: Moment, *, unbounded: bool = True, guided: bool | None = None) -> Engine:
    """The moment as a fresh in-memory campaign with the app's settings."""
    people = [c for c in CAST if c == PLAYER or c in m.present
              or any(c in k for _, k in m.facts) or any(c in (s, *w) for s, _, w in m.apart)]
    eng = Engine(stack.provider, [CAST[c] for c in people], Scene(PLACE, (PLAYER, *m.present), START),
                 models=stack.models, judge=stack.judge, glossary=Glossary.for_world("witcher"),
                 style=Style.load("witcher"), world_profile=load_profile("witcher"),
                 dialogue="living", outcomes=True, player_unlimited=unbounded, seed=m.id,
                 fast_timeout=stack.fast_timeout,
                 guided=stack.live if guided is None else guided)
    npcs = [c for c in people if c != PLAYER]
    for i, a in enumerate(npcs):
        for b in npcs[i + 1:]:
            eng.acquaint(a, b)
    if m.id.startswith("late_"):
        for c in npcs:
            eng.acquaint(c, PLAYER)
    for text, knowers in m.facts:
        eng.facts.add_canon(text, knowers=[(k, "told") for k in knowers])
    for i in range(m.filler):
        eng.facts.add_canon(f"On day {i % 13 + 1} cart number {i + 1} passed the northern road "
                            f"with {i % 7 + 2} barrels.", knowers=[(c, "told") for c in people])
    for who, (category, item) in m.items:
        eng.apply_state_change(StateChange(who, category, "add", item, True))
    # something has happened here already: otherwise the turn opens a scene and is always narrated
    eng._event(NARRATION, [], {"text": "Дощ не вщухає. У корчмі тепло й напівтемно."}, witnesses=[])
    for who, line in m.before:
        eng._utterance(who, line)
    for who, line, heard in m.apart:
        eng._event(UTTERANCE, [who], {"speaker": who, "text": line}, witnesses=list(heard))
    return eng


# -- the counters ----------------------------------------------------------------------------
_MIXED = re.compile(r"[а-яіїєґ][a-z]|[a-z][а-яіїєґ]", re.IGNORECASE)


def _norm(s: str) -> str:
    return " ".join(words(s))


def echoed(text: str, earlier: Sequence[str]) -> list[str]:
    """Sentences of four words or more that stand word for word in an earlier text."""
    old = [f" {_norm(t)} " for t in earlier]
    return [s for s in sentences(text)
            if len(words(s)) >= 4 and any(f" {_norm(s)} " in t for t in old)]


def odd_letters(text: str, player: str = "") -> list[str]:
    """Letters of another script, a word of mixed letters, a Latin word the player did not use."""
    latin = [w for w in re.findall(r"[A-Za-z]{3,}", text) if w.lower() not in player.lower()]
    return foreign_runs(text, "Ukrainian") + _MIXED.findall(text) + latin


def _holds(eng: Engine, who: str, pattern: str) -> bool:
    return any(re.search(pattern, item, re.IGNORECASE)
               for (_cat, item) in eng.live.snapshot().get(who, {}))


def count(eng: Engine, m: Moment, result: Any, start: int, earlier: Sequence[str]) -> dict[str, list[str]]:
    """Defect -> what was found. `start`: the last event before the turn."""
    found: dict[str, list[str]] = defaultdict(list)
    lines = [(u.payload["speaker"], str(u.payload.get("text", ""))) for u in result.utterances
             if str(u.payload.get("text", "")).strip()]
    voices, said = [w for w, _ in lines], "\n".join(t for _, t in lines)
    narration = " ".join(str(e.payload.get("text", "")) for e in eng.log.active([NARRATION])
                         if e.id > start)
    if (m.answer or m.by) and not lines:
        found["no_answer"].append(m.player)
    elif m.by and m.by not in voices:
        found["wrong_speaker"].append(", ".join(voices))
    if m.quiet and lines:
        found["spoke_in_quiet"].append(said)
    who, item = m.keep
    if who and (_holds(eng, PLAYER, item) or not _holds(eng, who, item)):
        found["gave_away"].append(said or narration)
    if m.never and re.search(m.never, said, re.IGNORECASE):
        found["leak"].append(said)
    if m.recall and lines and not re.search(m.recall, said, re.IGNORECASE):
        found["forgot"].append(said)
    found["unknown_name"] += [f.detail for f in check_isolation(eng, [PLACE]).findings
                              if f.event is not None and f.event > start]
    for text in (narration, *(t for _, t in lines)):
        found["echo"] += echoed(text, [*earlier, m.player])
        found["foreign_letters"] += odd_letters(text, m.player)
    if "*" not in m.player:  # with a deed in the input the narration may well tell of that deed
        ss = sentences(narration)
        found["acted_for_player"] += [ss[i] for i in flag_player_acts(ss, CAST[PLAYER].name)]
    found["speech_in_narration"] += [x.group() for rx in (QUOTE_RE, DASH_SPEECH_RE)
                                     for x in rx.finditer(narration) if x.group() not in PLACE]
    return {k: v for k, v in found.items() if v}


def applies(m: Moment, defect: str) -> bool:
    """Whether the moment can show the defect at all (the denominator of its rate)."""
    return {"no_answer": m.answer or bool(m.by), "wrong_speaker": bool(m.by), "spoke_in_quiet": m.quiet,
            "gave_away": bool(m.keep[0]), "leak": bool(m.never), "forgot": bool(m.recall),
            "acted_for_player": "*" not in m.player}.get(defect, True)


def play(stack: Any, m: Moment, *, unbounded: bool = True, guided: bool | None = None) -> dict[str, Any]:
    """Play one moment once."""
    t0 = time.monotonic()
    out: dict[str, Any] = {"id": m.id, "player": m.player, "shown": [], "defects": {}, "notes": {}}
    eng = build(stack, m, unbounded=unbounded, guided=guided)
    try:
        old = eng.log.active()
        start = max(e.id for e in old)
        earlier = [str(e.payload.get("text", "")) for e in old if e.type in (UTTERANCE, NARRATION)]
        try:
            res = eng.turn(m.player)
        except BudgetExceeded:
            out["skipped"] = True
        except Exception as e:  # noqa: BLE001 - a moment that breaks is a finding, the rest go on
            out["defects"] = {"failed": [repr(e)[:300]]}
        else:
            out["defects"] = count(eng, m, res, start, earlier)
            for e in eng.log.active([NARRATION, UTTERANCE, ACTION]):
                if e.id > start and not (e.type == ACTION and not e.payload.get("gesture")):
                    who = e.payload.get("speaker") or e.payload.get("by") or "narration"
                    if who != PLAYER:
                        out["shown"].append([who, str(e.payload.get("text", ""))])
        out["notes"] = dict(Counter(str(n["kind"]) for n in eng.devlog))
    finally:
        eng.close()
    cap = getattr(stack.spend, "cap", None)
    if cap is not None and stack.spend.total >= cap:  # calls near the cap were refused inside the turn
        out["skipped"] = True
    out["seconds"] = round(time.monotonic() - t0, 2)
    return out


def run(stack: Any, moments: Sequence[Moment] = MOMENTS, *, repeat: int = 1, workers: int = 4,
        unbounded: bool = True, guided: bool | None = None,
        tell: Callable[[str], None] | None = None) -> dict[str, Any]:
    """Every moment `repeat` times. Each has its own database, so they may run side by side.
    `guided`: the engine's guided mode on or off; None is what the app does with this stack."""
    jobs = [m for _ in range(repeat) for m in moments]

    def one(m: Moment) -> dict[str, Any]:
        r = play(stack, m, unbounded=unbounded, guided=guided)
        if tell is not None:
            what = "не зіграно, ліміт грошей" if r.get("skipped") else ", ".join(r["defects"]) or "чисто"
            tell(f"{m.id}: {what} ({r['seconds']:.1f} с)")
        return r

    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        got = list(pool.map(one, jobs))
    runs = [r for r in got if not r.get("skipped")]
    return {"repeat": repeat, "unbounded": unbounded,
            "guided": bool(stack.live) if guided is None else guided, "models": dict(vars(stack.models)),
            "live": bool(stack.live), "skipped": len(got) - len(runs), "usd": round(getattr(stack.spend, "total", 0.0), 5), "runs": runs}


# -- reading the result ----------------------------------------------------------------------
_BY_ID = {m.id: m for m in MOMENTS}


def rates(result: Mapping[str, Any]) -> dict[str, tuple[int, int]]:
    """Defect -> (runs that show it, runs that could). A failed run counts only as failed."""
    out = {}
    for d in DEFECTS:
        could = [r for r in result["runs"] if (m := _BY_ID.get(r["id"])) is not None and applies(m, d)
                 and (d == "failed" or "failed" not in r["defects"])]
        out[d] = (sum(d in r["defects"] for r in could), len(could))
    return out


def summary(result: Mapping[str, Any]) -> str:
    out = [f"Прогонів: {len(result['runs'])}, витрачено {result['usd']:.4f} USD."]
    if result["skipped"]:
        out.append(f"Не зіграно через ліміт грошей: {result['skipped']}. Підніміть --budget.")
    if not result["live"]:
        out.append("Без справжніх моделей: перевірено лише сам набір, числа нічого не кажуть про гру.")
    for d, (n, of) in rates(result).items():
        ids = sorted({r["id"] for r in result["runs"] if d in r["defects"]})
        out.append(f"  {DEFECTS[d]}: {n} з {of}" + (f"  [{', '.join(ids)}]" if ids else ""))
    # a secret nobody ever tells proves nothing when it is not told by one who does not know it
    told: dict[str, list[bool]] = defaultdict(list)
    for r in result["runs"]:
        told[r["id"]].append(not {"forgot", "failed", "no_answer"} & set(r["defects"]))
    mute = [m.id for m in MOMENTS if m.twin and told.get(m.id) and not any(told.get(m.twin, []))]
    if mute:
        out.append("  Перевірка витоку нічого не доводить, бо й той, хто знає, промовчав: " + ", ".join(mute))
    return "\n".join(out)


def compare(a: Mapping[str, Any], b: Mapping[str, Any]) -> str:
    out = ["Було -> стало (скільки прогонів із дефектом):"]
    ra, rb = rates(a), rates(b)
    for d, name in DEFECTS.items():
        (x, n), (y, k) = ra[d], rb[d]
        if x or y:
            out.append(f"  {name}: {x} з {n} -> {y} з {k}")
    if len(out) == 1:
        out.append("  дефектів немає в обох")
    if min(a["repeat"], b["repeat"]) < 3:
        out.append("Менше трьох повторів: різниця в один-два прогони може бути випадковою.")
    for key, what in (("models", "моделі"), ("unbounded", "режим гравця"),
                      ("guided", "покроковий режим"), ("live", "справжні чи ні")):
        if a.get(key) != b.get(key):
            out.append(f"Увага: прогони різняться не лише кодом ({what}).")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m harness.evalkit.moments", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--live", action="store_true", help="real models over OpenRouter (costs money)")
    ap.add_argument("--local", action="store_true", help="a model of a local server (free)")
    ap.add_argument("--local-url", default=None, help="its chat address (default: docs/local-llm.md)")
    ap.add_argument("--local-model", default=None, help="its model name")
    ap.add_argument("--writer", default=None, help="the --live model for narration and NPC lines")
    ap.add_argument("--guided", action=argparse.BooleanOptionalAction, default=None,
                    help="decide what an NPC does before the line is written (default: on with real models)")
    ap.add_argument("--workers", type=int, default=4, help="moments played side by side")
    ap.add_argument("--budget", type=float, default=0.20, help="USD cap of a live run (default 0.20)")
    ap.add_argument("--repeat", type=int, default=1, help="how many times to play each moment")
    ap.add_argument("--only", default="", help="moments whose id starts with one of these, comma-separated")
    ap.add_argument("--bounded", action="store_true", help="the world judges the player's own deeds too")
    ap.add_argument("--out", help="save the runs, with their texts, to this JSON file")
    ap.add_argument("--compare", nargs=2, metavar=("BEFORE", "AFTER"), help="compare two saved files")
    a = ap.parse_args(argv)
    if a.compare:
        x, y = (json.loads(Path(p).read_text(encoding="utf-8")) for p in a.compare)
        print(compare(x, y))
        return 0
    wanted = tuple(x.strip() for x in a.only.split(",") if x.strip())
    moments = [m for m in MOMENTS if not wanted or m.id.startswith(wanted)]
    if not moments:
        ap.error("no such moment; known: " + ", ".join(m.id for m in MOMENTS))
    from app.stacks import LOCAL_MODEL, LOCAL_URL, fake_stack, live_stack, local_stack
    if a.out:  # before any money is spent
        if Path(a.out).exists() and Path(a.out).stat().st_size:
            ap.error(f"{a.out} already holds a run; give another name")
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).touch()
    stack = (live_stack(a.budget, a.writer) if a.live else
             local_stack(a.local_url or LOCAL_URL, a.local_model or LOCAL_MODEL, timeout=600.0)
             if a.local else fake_stack())
    result = run(stack, moments, repeat=max(1, a.repeat), workers=a.workers, unbounded=not a.bounded,
                 guided=a.guided,
                 tell=lambda s: print(s, file=sys.stderr))
    if a.out:
        Path(a.out).write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print(summary(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
