"""Long seeded offline sessions with random actions, interruptions and rollbacks, checking
invariants after every step. No network, no book text, no paid model: a scripted provider and judge
give varied (also broken) outputs.

    python -m tests.soak --seed 3 --turns 300 --start package
    python -m tests.soak --seed 3 --turns 100 --start default --mode game

A run is reproduced by its seed, start, mode and turn count (engine mode is deterministic; game mode
uses threads, so only the random operations and outputs repeat, not the timing).

Markers: random made-up words are planted in secrets, private reads, unaware elements, player turns
and model outputs. Every prompt sent to the provider is scanned: a marker may appear only in the
prompt of someone who has a channel to it (witness, participant, knower, its own speaker).
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import random
import re
import sys
import tempfile
import threading
import time
import traceback
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app import newgame, vizima
from app.campaigns import Stack, open_campaign
from app.game import Busy, Ended, Game, Refused
from app.stacks import FakeUk
from harness import items, readable
from harness.decisions import full_role
from harness.judge import FakeJudge, JudgeError
from harness.models import (
    NARRATION,
    INTERNAL, INVENTORY, PLAYER, STATE_CHANGE, UTTERANCE,
)
from harness.outcome import CampaignEnded
from harness.pipeline import Engine, ExtractionRejected, InterruptionError, ModelConfig
from harness.providers import ProviderError
from harness.state import StateChange, StateError
from harness.streaming import InterruptHandle
from harness.world.world import World

ROOT = Path(__file__).resolve().parent.parent
LETTERS = "бвгджзклмнпрстфхцчш"
MARK = re.compile("ъ[" + LETTERS + "]{8}")
STARTS = ("default", "vizima", "package", "canon")


class Violation(AssertionError):
    pass


# -- markers ------------------------------------------------------------------------------------

class Markers:
    def __init__(self, rng: random.Random) -> None:
        self.rng = rng
        self.lock = threading.Lock()
        self.of_call = threading.local()  # the scripted model's own rng while it answers
        self.origin: dict[str, str] = {}  # token -> the role that wrote it (viewer id or kind)
        self.static: dict[str, set[str]] = {}  # tokens whose first viewers are fixed

    def new(self, origin: str, viewers: set[str] | None = None) -> str:
        with self.lock:
            rng = getattr(self.of_call, "rng", None) or self.rng
            tok = "ъ" + "".join(rng.choice(LETTERS) for _ in range(8))
            self.origin[tok] = origin
            if viewers is not None:
                self.static[tok] = set(viewers)
            return tok


# -- scripted model ------------------------------------------------------------------------------

NAMES = ("Горст", "Ельза", "Велерад", "Фольтест", "Ґеральт", "Барт", "Йеннефер", "Рагнар")
NEWCOMERS = ("рябий рибалка з сіттю", "стара жінка з кошиком", "худий писар у плащі",
             "кульгавий солдат", "руда дівчинка")
ITEM_POOL = ("ніж", "кошіль", "мішок", "лист", "ключ", "ліхтар", "яблуко", "перстень", "бинт",
             "фляга", "карта", "подряпина", "синець", "плащ", "капелюх")
BOXES = ("торба", "скриня", "гаманець")
WORDS = ("млин", "гребля", "корчма", "стража", "гроші", "ніч", "вовк", "дорога", "король",
         "пиво", "меч", "вдова", "староста", "чудовисько", "міст", "брама")


class Chaos:
    """A Provider: answers by the role in the system prompt. Every prompt is recorded."""

    def __init__(self, seed: int, markers: Markers, *, parallel: bool, faults: float) -> None:
        # one rng per call, from the role and how often it has asked: calls that run on other
        # threads (portraits, records) come in any order and must not change each other's answers
        self.seed, self.rng = seed, random.Random()
        self.parallel_ok = parallel
        self.markers, self.faults = markers, faults
        self.lock = threading.RLock()
        self.prompts: list[tuple[str, str]] = []  # (role, all message text)
        self.fallback = FakeUk()
        self.state: dict = {}  # a snapshot of the live state, set by the driver before a step
        self.slow = 0.0  # seconds a slow narrator/NPC answer sleeps
        self.roles: Counter = Counter()

    def words(self, n: int) -> str:
        return " ".join(self.rng.choice(WORDS) for _ in range(n))

    def stream(self, model, messages):  # type: ignore[no-untyped-def]
        yield self.complete(model, messages)

    def complete(self, model, messages):  # type: ignore[no-untyped-def]
        role = full_role(messages)
        text = "\n".join(m["content"] for m in messages)
        with self.lock:
            self.prompts.append((role, text))
            self.roles[role] += 1
            r = self.rng = random.Random(f"{self.seed}/{role}/{self.roles[role]}")
            self.markers.of_call.rng = r
            slow = self.slow and role.split(":")[0] in ("narrator", "npc") and r.random() < 0.02
            if r.random() < self.faults:
                raise ProviderError(f"{model}: scripted failure")
            try:
                out = self._answer(role, text, messages)
            finally:
                self.markers.of_call.rng = None
        if slow:
            time.sleep(self.slow)
        return out

    def _answer(self, role: str, text: str, messages: list) -> str:
        r, sys_ = self.rng, messages[0]["content"]
        if role.startswith("npc"):
            return self._line(role[5:])
        if role == "narrator" and "narrator of a role-playing" in sys_:
            return self._narration()
        if role == "extractor":
            return self._extract(messages[1]["content"])
        if "List every OTHER person" in sys_:
            return r.choice(("none", "none", "none", r.choice(NEWCOMERS),
                             "\n".join(r.sample(NEWCOMERS, 2))))
        if role == "director: actions":
            if r.random() < 0.5:
                return ""
            return "\n".join(f"- чоловік оглядає {r.choice(WORDS)}"
                             for _ in range(r.randint(1, 3)))
        if role == "reader":
            if "search terms" in sys_:
                return r.choice(('{"terms": ["млин", "гроші"]}', "не json", '{"terms": []}'))
            seen = MARK.findall(messages[1]["content"])
            body = f"Там записано: {self.words(4)} {seen[0] if seen else ''}".strip()
            return r.choice((
                json.dumps({"found": True, "text": body, "records": [body]}, ensure_ascii=False),
                json.dumps({"found": False}), "{broken"))
        if role == "translator":
            try:
                return json.dumps(json.loads(messages[1]["content"]), ensure_ascii=False)
            except ValueError:
                return "[]"
        if role == "assistant":
            return "\n".join(f"*озираюся* Що з {r.choice(WORDS)}?" for _ in range(3))
        if role == "world: rumour":
            return f"Кажуть, {self.words(5)}."
        return self.fallback.complete("x", messages)

    def _line(self, name: str) -> str:
        r = self.rng
        roll = r.random()
        if roll < 0.04:
            return ""
        if roll < 0.06:
            return "— " + " ".join(self.words(8) + "." for _ in range(150))
        if roll < 0.08:
            return "*мовчить* 🙂 \"лапки «незакриті *зірочка"
        parts = [f"{self.words(r.randint(2, 9)).capitalize()}."]
        if r.random() < 0.3:
            parts.append(f"Мене звати {name}.")
        if r.random() < 0.6:
            parts.insert(r.randint(0, len(parts)), self.markers.new(f"npc:{name}") + ".")
        line = "— " + " ".join(parts)
        if r.random() < 0.25:
            line += f" — озирнувся, чухаючи шию. — {self.words(3).capitalize()}?"
        return line

    def _narration(self) -> str:
        r = self.rng
        roll = r.random()
        if roll < 0.05:
            return ""
        if roll < 0.07:
            return " ".join(self.words(12).capitalize() + "." for _ in range(200))
        out = [self.words(r.randint(5, 14)).capitalize() + "."]
        if r.random() < 0.5:
            out.append(f"У кутку {self.markers.new('narrator')} {self.words(2)}.")
        if r.random() < 0.15:
            out.append(f"Заходить {r.choice(NEWCOMERS)}.")
        if r.random() < 0.05:
            out.append("— Стій! — гукає хтось.")
        if r.random() < 0.03:
            out.append("天天爱彩票")
        return " ".join(out)

    def _extract(self, body: str) -> str:
        r = self.rng
        roll = r.random()
        if roll < 0.03:
            return r.choice(("не json", "[]", '{"other": 1}',
                             '{"new_facts": [{"content": "x", "source": "nobody"}]}',
                             '{"new_facts": [{"content": "x", "knowers": []}]}'))
        m = re.search(r"<one of: ([^>]*)>", body)
        keys = m.group(1).split(", ") if m else ["narration"]
        segments = dict(re.findall(r"^\[([^\]\n]+)\] (.*)$", body, re.M))
        facts = []
        for k in keys:
            if r.random() < 0.5:
                seen = MARK.findall(segments.get(k, ""))
                extra = f" {seen[0]}" if seen and r.random() < 0.7 else ""
                if r.random() < 0.15:
                    extra += f" {self.markers.new('extractor')}"
                facts.append({"content": f"Хтось сказав про {self.words(3)}{extra}.", "source": k,
                              "notability": round(r.random(), 2)})
        changes = [c for _ in range(r.randint(0, 3)) if (c := self._change(r.choice(keys)))]
        return json.dumps({"new_facts": facts, "state_changes": changes}, ensure_ascii=False)

    def _change(self, source: str) -> dict | None:
        r = self.rng
        who = r.choice([PLAYER, PLAYER, *[c for c in self.state]] or [PLAYER])
        elems = list(self.state.get(who, {}).values())
        boxes = [e for e in elems if e.id and e.item.split(" ")[0] in BOXES]
        base = {"character": who, "source": source}
        where = ["worn", "in_hand", "on:стіл"] + [f"in:{b.id}" for b in boxes]
        if not elems or r.random() < 0.45:
            item = r.choice(BOXES) if r.random() < 0.25 else r.choice(ITEM_POOL)
            if r.random() < 0.5:
                item += f" {self.words(1)}"
            add = {**base, "category": r.choice(("inventory", "equipment", "injury", "clothing",
                                                 "internal", "appearance")),
                   "op": "add", "item": item, "observable": r.random() < 0.7}
            if r.random() < 0.5:
                add["location"] = r.choice(where + ["in:item:nothing"])
            return add
        el = r.choice(elems)
        if r.random() < 0.05 and not el.aware:
            return None
        op = r.choice(("remove", "move", "move", "open", "reveal", "hide", "realize"))
        if not el.aware:
            op = r.choice(("move", "hide"))  # an unaware element stays unaware in the soak
        ch = {**base, "category": el.category, "op": op, "item": el.item}
        if el.id and r.random() < 0.7:
            ch["id"] = el.id
        if op == "move":
            ch["location"] = r.choice(where + ([f"in:{el.id}"] if el.id else []))
        return ch


class ChaosJudge(FakeJudge):
    """Random typed answers, weighted by the question's tag."""

    YES = {"narrator_speech": 0.04, "unknown_claim": 0.08, "character_death": 0.0,
           "name_binds": 0.7, "canon_drift": 0.05, "portrait_switch": 0.15, "salience": 0.35,
           "challenge_still_has": 0.25, "npc_act_against_player": 0.15, "cast_plausible": 0.8,
           "outcome_attempt": 0.3, "director_also": 0.2, "commitment_contradiction": 0.1}

    def __init__(self, seed: int, *, death: float = 0.0, error: float = 0.0) -> None:
        super().__init__()
        self.seed, self.rng, self.asked = seed, random.Random(), Counter()
        self.death, self.error = death, error
        self.lock = threading.Lock()

    def ask(self, state, questions):  # type: ignore[no-untyped-def]
        with self.lock:
            tags = "+".join(str(q.tag) for q in questions.values())
            self.asked[tags] += 1
            self.rng = random.Random(f"{self.seed}/{tags}/{self.asked[tags]}")
            if self.rng.random() < self.error:
                raise JudgeError("scripted judge failure")
            return {n: self._make(q, self._answer(q, state)) for n, q in questions.items()}

    def _answer(self, q, state):  # type: ignore[no-untyped-def]
        r, tag = self.rng, q.tag
        if q.kind == "yes_no":
            p = self.death if tag == "character_death" else self.YES.get(tag, 0.25)
            return r.random() < p
        if q.kind == "choice":
            opts = list(q.options)
            if tag == "director_next" and any("This exchange so far" in str(x) for x in state) \
                    and PLAYER in opts and r.random() < 0.6:
                return PLAYER
            for stay, p in (("stay", 0.85), ("none", 0.8)):  # world: moving and waiting are rare
                if tag in ("move", "wait", "interpret_move", "interpret_wait") and stay in opts \
                        and r.random() < p:
                    return stay
            if tag == "outcome_verdict" and r.random() < 0.6:
                return opts[0]
            return r.choice(opts)
        return q.lo + r.random() * (len(q.legend) - 1)


# -- starting points -----------------------------------------------------------------------------

def make_canon_store(path: Path) -> Path:
    """A made-up canon store for the Vizima start (no book text)."""
    from harness.canon.store import add_record, create_store

    con = create_store(path)
    people = {"char:geralt": "Ґеральт", "char:innkeeper": "корчмар", "char:velerad": "Велерад",
              "char:foltest": "Фольтест"}
    colls = {"coll:vizim-guards": "стражники", "coll:vizim-townsfolk": "мешканці Визіма",
             "coll:vizim-officials": "міська влада Визіма"}
    places = {"place:lynvar-gate": "брама Линварів", "place:pid-lysom": "«Під Лисом»",
              "place:vizim": "Визім", "place:old-palace": "старий палац",
              "place:guardroom": "кімнатка над кордегардією",
              "place:кабінет-бургомістра": "кабінет бургомістра",
              "place:зал-де-король-приймає": "зал, де король приймає",
              "place:зруйнована-кімната-старого-палацу": "зруйнована кімната старого палацу",
              "place:подвір-я-старого-палацу": "подвір'я старого палацу"}
    for table, typ in ((people, "person"), (colls, "collective"), (places, "place")):
        for i, n in table.items():
            con.execute("INSERT INTO entity(id,type,name) VALUES (?,?,?)", (i, typ, n))
            con.execute("INSERT INTO canon_alias VALUES (?,?)", (i, n))
    for ent, role in (("char:geralt", "witcher"), ("char:innkeeper", "innkeeper"),
                      ("char:velerad", "burgomaster"), ("char:foltest", "king")):
        con.execute("INSERT INTO canon_character VALUES (?,?,?,?,?,?,?)",
                    (ent, f"{role} of Vizima", role, "known in town", "[]", 1,
                     1 if ent == "char:innkeeper" else 0))
    places_cycle = ("place:pid-lysom", "place:кабінет-бургомістра", "place:зал-де-король-приймає",
                    "place:guardroom", "place:vizim")
    who = ("char:geralt", "char:innkeeper", "char:velerad", "char:foltest")
    for i in range(40):  # events over many days, so waits and skips meet them
        t, day = 900 + i * 11 * 60, 1 + (900 + i * 11 * 60) // 1440
        place = places_cycle[i % len(places_cycle)]
        parts = [who[i % 4], who[(i // 2 + 1) % 4]]
        gist = f"Вигадана подія номер {i}: хтось щось робить."
        rid = add_record(con, "canon_event", gist, t_from=t, t_prec="hour", place=place,
                         notability=0.3 + (i % 3) * 0.3)
        con.execute(
            "INSERT INTO canon_event(id, ekind, loudness, order_key, when_prec, confidence, review,"
            " day, part, quote, lines, local_id, day_to, gist_uk, kw_uk, time_conf, time_basis) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (rid, "other", 0.3 + (i % 3) * 0.3, rid, "hour", 0.9, "ok", day, "x", "", "[1]",
             f"e{i}", day, gist, "", 0.9, "test"))
        con.execute("INSERT INTO canon_event_fts(rowid, text) VALUES (?,?)", (rid, gist))
        for p in dict.fromkeys(parts):
            con.execute("INSERT INTO canon_participant VALUES (?,?,?)", (rid, p, "actor"))
            con.execute("INSERT INTO canon_knower VALUES (?,?,?,?,?,?,?,?)",
                        (rid, p, "witnessed", None, 0, t, "hour", None))
    con.commit()
    con.close()
    return path


PACKAGE = """\
version: 1
world: witcher
player:
  outsider: true
  name: Ілько
  description: Інженер із чужого краю, ішов лісом і опинився тут.
  appearance: невисокий чоловік в окулярах
  latent:
    - у ньому дрімає сила {latent}
  inventory:
    - name: торба
      where: worn
      container: true
    - name: щоденник
      where: торба
    - name: окуляри
      where: worn
start:
  place: корчма край шляху
  who_is_here:
    - name: Барт
      role: корчмар
      look: лисий чоловік у фартусі
    - role: мандрівна швачка
      look: жінка з голками в комірі
"""


@dataclass
class Opened:
    camp: Any
    opener: Any  # opener(new) -> Campaign, the app's own path (new=False: reopen)
    latent: str | None


def build(start: str, stack: Stack, root: Path, markers: Markers) -> Opened:
    latent = None
    if start == "default":
        def opener(new: bool):  # type: ignore[no-untyped-def]
            return open_campaign(stack, root=root, new=new, data_file=root / "no-character.md")
    elif start == "vizima":
        def opener(new: bool):  # type: ignore[no-untyped-def]
            return vizima.open_vizima(stack, root=root, new=new, canon_db=False, seed=1)
    elif start == "canon":
        db = make_canon_store(root / "canon.db")

        def opener(new: bool):  # type: ignore[no-untyped-def]
            return vizima.open_vizima(stack, root=root, new=new, canon_db=db, seed=1)
    elif start == "package":
        latent = markers.new("latent", set())
        pkg = newgame.parse(PACKAGE.format(latent=latent))

        def opener(new: bool):  # type: ignore[no-untyped-def]
            if new:
                return newgame.open_package(stack, pkg, root=root, canon_db=False,
                                            name="game-soak")  # the name seeds the people
            return newgame.reopen(stack, (root / "current.txt").read_text().strip(), root=root,
                                  canon_db=False)
    else:
        raise ValueError(start)
    return Opened(opener(True), opener, latent)


def plant(opened: Opened, markers: Markers, rng: random.Random) -> None:
    """A secret per NPC, known to that NPC only; a note with private content the player holds."""
    eng: Engine = opened.camp.engine
    for cid in list(eng.profiles):
        if cid != PLAYER and not cid.startswith("coll"):
            tok = markers.new(f"npc:{cid}", {cid})
            eng.facts.add_canon(f"Таємниця: {tok} {rng.choice(WORDS)}.",
                                game_time=eng.scene.time, knowers=[(cid, "told")])
    tok = markers.new("read", {PLAYER})
    note = "записка таємна"
    iid = items.mint_id(note, items.all_ids(eng.live.snapshot()))
    eng.apply_state_change(StateChange(PLAYER, INVENTORY, "add", note, True, id=iid,
                                       location="worn"))
    meta = dict(readable.inventory_meta(eng))
    meta[iid] = {"content": f"У записці: {tok} і ще трохи про млин."}
    with eng.conn:
        eng.conn.execute("INSERT OR REPLACE INTO campaign_meta (key, value) VALUES (?,?)",
                         ("inventory_meta", json.dumps(meta, ensure_ascii=False)))


# -- invariants ----------------------------------------------------------------------------------

def live_view(eng: Engine) -> dict[str, Any]:
    """Everything a reopened campaign must rebuild from disk."""
    sc = eng.scene
    out: dict[str, Any] = {
        "scene": (sc.location, sorted(sc.present), sorted(sc.outside), sc.time),
        "state": {c: sorted(repr(e) for e in v.values())
                  for c, v in eng.live.snapshot().items() if v},
    }
    for cid in sorted(eng.profiles):
        mem = eng.deriver.derive(cid, sc.time, debug=True)
        p = eng.profiles[cid]
        out[f"who:{cid}"] = (
            p.name, p.appearance, p.portrait,
            [(i.fact.content, i.knower.how, i.knower.source) for i in mem.knows],
            sorted(eng.names.known_set(cid)),
            [e.payload.get("text") for e in mem.intents],
            [(a.stance, round(a.magnitude, 3), a.fact_id) for a, _ in mem.attitudes],
            eng.ctx.rung_of(cid),
        )
    return out


def diff_views(a: dict[str, Any], b: dict[str, Any]) -> str:
    keys = [k for k in {*a, *b} if a.get(k) != b.get(k)]
    return "; ".join(f"{k}: live={str(a.get(k))[:200]} rebuilt={str(b.get(k))[:200]}"
                     for k in sorted(keys)[:3])


def check_log(eng: Engine) -> None:
    active = {e.id: e for e in eng.log.active()}
    last_time = 0
    for e in active.values():
        if e.cause_id is not None and e.cause_id not in active:
            raise Violation(f"live {e.type} #{e.id} is caused by retracted #{e.cause_id}")
        for key in ("utterance_event", "event_id"):
            ref = e.payload.get(key)
            if isinstance(ref, int) and ref not in active:
                raise Violation(f"live {e.type} #{e.id} refers to retracted #{ref} ({key})")
        fid = e.payload.get("fact_id")
        if isinstance(fid, int) and e.type.startswith("world") and eng.facts.get(fid) is None:
            raise Violation(f"live {e.type} #{e.id} is about retracted fact {fid}")
        if e.type in ("utterance", "narration", "action", "interruption", "scene_entry"):
            if e.game_time < last_time:
                raise Violation(f"time goes back in the log: #{e.id} {e.type} at {e.game_time} "
                                f"after {last_time}")
            last_time = e.game_time


def check_state(eng: Engine) -> None:
    snap = eng.live.snapshot()
    ids: Counter = Counter(el.id for v in snap.values() for el in v.values() if el.id)
    if dup := [i for i, n in ids.items() if n > 1]:
        raise Violation(f"two elements share an id: {dup}")
    for who, elems in snap.items():
        by_id = {e.id: e for e in elems.values() if e.id}
        for el in elems.values():
            loc = el.location
            if loc is None or loc in ("worn", "in_hand") or loc.startswith("on:"):
                pass
            elif loc.startswith(items.IN):
                seen, cur = {el.id}, loc[len(items.IN):]
                while True:
                    if cur in seen:
                        raise Violation(f"{who}: container cycle at {el.item!r}")
                    seen.add(cur)
                    box = by_id.get(cur)
                    if box is None:
                        raise Violation(f"{who}: {el.item!r} is inside {cur!r}, which "
                                        f"{who} does not have")
                    if not (box.location or "").startswith(items.IN):
                        break
                    cur = box.location[len(items.IN):]
            else:
                raise Violation(f"{who}: {el.item!r} has no valid location: {loc!r}")


class Checker:
    def __init__(self, soak: "Soak") -> None:
        self.s = soak
        self.scanned = 0

    def _viewer(self, eng: Engine, role: str) -> str | None:
        if role.startswith("npc: "):
            name = role[5:]
            return next((p.id for p in eng.profiles.values() if p.name == name), None)
        if role in ("narrator", "assistant", "translator"):
            return PLAYER
        if role == "extractor":
            return "extractor"
        return None

    def allowed(self, eng: Engine, since: int | None = None) -> dict[str, set[str]]:
        """Token -> who has a channel to it now. `since`: what a fact's knower learned after that
        event counts too, even if the turn failed afterwards (the prompt was built before)."""
        m = self.s.markers
        out: dict[str, set[str]] = {t: set(v) for t, v in m.static.items()}

        def give(text: str, who: set[str]) -> None:
            for t in MARK.findall(text):
                out.setdefault(t, set()).update(who)

        for e in eng.log.active():
            p = e.payload
            who = {*e.witnesses, *e.participants}
            who |= {p.get("speaker"), p.get("by"), p.get("actor")} - {None}
            if e.type == "narration":  # the player reads it
                who.add(PLAYER)
            if e.type == "correction":  # the note is fed to the writer of the wrong output
                who = {p["npc"]} if p.get("npc") else {PLAYER}
            if e.type == STATE_CHANGE:
                who = {p["character"]} if p.get("aware", True) else set()
                give(str(p.get("item", "")), who)
                continue
            for k in ("text", "line", "explanation", "request", "records"):
                if k in p:
                    give(str(p[k]), who)
        for r in eng.conn.execute(
                "SELECT f.id, f.content FROM facts f WHERE (f.source_event_id IS NULL OR "
                "f.source_event_id NOT IN (SELECT event_id FROM rollbacks))"):
            if MARK.search(r["content"]):
                who = {k[0] for k in eng.conn.execute(
                    "SELECT character FROM fact_knowers WHERE fact_id=? AND (event_id IS NULL OR "
                    "event_id NOT IN (SELECT event_id FROM rollbacks) OR event_id>?)",
                    (r["id"], 10**18 if since is None else since))}
                if not eng.conn.execute("SELECT 1 FROM fact_knowers WHERE fact_id=?",
                                        (r["id"],)).fetchone():
                    who = {PLAYER}  # narrator-only scenery: nobody's knowledge
                give(r["content"], who)
        return out

    def prompts(self, eng: Engine, born_before: set[str], first_event: int) -> None:
        """Every prompt since the last check: no marker without a channel, no unknown name.
        `first_event`: names learned after it count, even if that turn failed afterwards."""
        self.learned = {(p["viewer"], p["subject"]) for r in eng.conn.execute(
            "SELECT payload FROM events WHERE type='name_learned' AND id>?", (first_event,))
            for p in [json.loads(r["payload"])]}
        m = self.s.markers
        allowed = self.allowed(eng, first_event)
        prompts = self.s.provider.prompts[self.scanned:]
        self.scanned = len(self.s.provider.prompts)
        heard_by: dict[str, str] = {}
        for role, text in prompts:
            viewer = self._viewer(eng, role)
            if viewer is None:
                continue
            kind = role.split(":")[0]
            self.s.sizes.setdefault(kind, []).append((self.s.turn, len(text)))
            for t in set(MARK.findall(text)):
                if t not in born_before:
                    continue  # written during this very step: checked from the next one on
                who = allowed.get(t, set())
                origin = m.origin.get(t, "?")
                if viewer == "extractor":
                    if origin == "latent" or who:
                        continue  # the extractor is told the current state and this turn's text
                    raise Violation(f"retracted {origin} text {t} in an extractor prompt")
                mine = origin.startswith("npc:") and role == f"npc: {origin[4:]}"
                if viewer in who or mine or (origin.startswith("npc:") and origin[4:] == viewer):
                    continue
                raise Violation(f"{role} prompt holds {t} ({origin}), allowed only to "
                                f"{sorted(who)}: ...{text[max(0, text.find(t) - 200):text.find(t) + 60]!r}")
            if viewer == "extractor" or kind == "translator":
                continue
            self._names(eng, role, viewer, text, heard_by)

    def _names(self, eng: Engine, role: str, viewer: str, text: str,
               heard_by: dict[str, str]) -> None:
        names = eng.names
        if viewer not in heard_by:
            prof = eng.profiles.get(viewer)
            own = [prof.description, prof.core, prof.manner] if prof else []
            heard_by[viewer] = "\n".join(
                [*own, eng.ctx.intent or "", eng.ctx.limits or "",
                 *[str(e.payload.get("text", "")) for e in eng.log.active()
                   if viewer in e.witnesses or viewer in e.participants
                   or (viewer == PLAYER and e.type == "narration")]])
        leaked = [c for c in names.unknown_mentioned(viewer, text, heard_by[viewer])
                  if (viewer, c) not in self.learned]
        if leaked:
            c = leaked[0]
            at = names._pattern(c).search(text).start()  # type: ignore[union-attr]
            raise Violation(f"{role} prompt names {names.real(c)!r}, unknown to the viewer: "
                            f"...{text[max(0, at - 250):at + 60]!r}")

    def shown(self, eng: Engine, shown: str, where: str, born_before: set[str]) -> None:
        """Text on the player's screen."""
        allowed = self.allowed(eng)
        for t in set(MARK.findall(shown)):
            if t in born_before and PLAYER not in allowed.get(t, set()):
                raise Violation(f"{where} shows the player {t} "
                                f"({self.s.markers.origin.get(t)})")


# -- the driver ----------------------------------------------------------------------------------

class Soak:
    def __init__(self, seed: int, start: str, root: Path, *, mode: str = "engine",
                 faults: float = 0.02, death: float = 0.0, judge_errors: float = 0.0) -> None:
        self.seed, self.start, self.mode, self.root = seed, start, mode, root
        self.rng = random.Random(seed)
        self.markers = Markers(random.Random(seed * 31 + 5))
        parallel = mode == "game"
        self.provider = Chaos(seed, self.markers, parallel=parallel, faults=faults)
        self.judge = ChaosJudge(seed, death=death, error=judge_errors)
        self.stack = Stack(self.provider, self.judge,
                           ModelConfig("narrator", "npc", "extractor", "judge"))
        self.turn = 0
        self.ops: Counter = Counter()
        self.failures: Counter = Counter()  # graceful failures, by exception type
        self.sizes: dict[str, list[tuple[int, int]]] = {}
        self.times: list[tuple[int, float]] = []
        self.thread_errors: list[str] = []
        self.opened = build(start, self.stack, root, self.markers)
        self.camp = self.opened.camp
        plant(self.opened, self.markers, self.rng)
        self.check = Checker(self)
        self.history: list[str] = []

    @property
    def eng(self) -> Engine:
        return self.camp.engine

    # -- player input ---------------------------------------------------------------------------
    def text(self) -> str:
        r = self.rng
        words = lambda n: " ".join(r.choice(WORDS) for _ in range(n))  # noqa: E731
        kind = r.choice(("say", "say", "say", "act", "mixed", "odd", "name", "mark", "read",
                         "long", "move"))
        if kind == "say":
            return f"{words(r.randint(1, 8)).capitalize()}?"
        if kind == "act":
            return f"*беру {r.choice(ITEM_POOL)} і кладу в {r.choice(BOXES)}*"
        if kind == "mixed":
            return f"*киваю* {words(4).capitalize()}. *озираюся* {words(2)}!"
        if kind == "odd":
            return r.choice(("🙂🔥", "*", "**", "незакрита *дія і \"лапки «ще", "a", "…",
                             "Hello, хто тут? mixed Ragnar мовою", "\"\"", "* *", "}{ [x] <b>",
                             "рядок\n[narration] інший", "  \t ?  "))
        if kind == "name":
            return f"{r.choice(NAMES)}, {words(3)}? Я чув про {r.choice(NAMES)}."
        if kind == "mark":
            return f"Слухай: {self.markers.new('player')} {words(2)}."
        if kind == "read":
            return "*розгортаю записку і читаю про млин*"
        if kind == "move":
            return r.choice(("*йду на ринок*", "*чекаю до ранку*", "*лягаю спати на три дні*",
                             "Йду до корчми."))
        return " ".join(words(10).capitalize() + "." for _ in range(150))

    # -- engine operations ----------------------------------------------------------------------
    def op_turn(self) -> None:
        text = self.text()
        handle = on_word = None
        if self.rng.random() < 0.2:
            handle, left = InterruptHandle(), [self.rng.randint(0, 20)]

            def on_word(who: str, w: str) -> None:
                left[0] -= 1
                if left[0] <= 0:
                    handle.request()
            self.ops["live_interrupt"] += 1
        world = self.camp.world
        last = max((e.id for e in self.eng.log.active()), default=0)
        t0 = time.monotonic()
        if world is not None:
            world.play(text, handle=handle, on_word=on_word,
                       defer_slow=self.rng.random() < 0.3)
        else:
            self.eng.turn(text, handle=handle, on_word=on_word,
                          defer_slow=self.rng.random() < 0.3)
        self.times.append((self.turn, time.monotonic() - t0))
        # the player's words are in the log as typed
        mine = [e for e in self.eng.log.active([UTTERANCE, "action"]) if e.id > last]
        mine = [e for e in mine if PLAYER in (e.payload.get("speaker"), e.payload.get("actor"))]
        first = next((e for e in mine), None)
        got = str(first.payload.get("raw", first.payload["text"])) if first else None
        if got != text:
            raise Violation(f"the player's words are not kept verbatim: {text!r} -> {got!r}")

    def _npc_lines(self) -> list:
        return [e for e in self.eng.log.active([UTTERANCE]) if e.payload.get("speaker") != PLAYER]

    def op_cut(self) -> None:
        last = self.eng.log.last_npc_utterance()
        if last is None:
            return
        n = len(last.payload["text"].split())
        k = self.rng.randint(0, n + 1)
        try:
            self.eng.interrupt_retroactive(k)
        except InterruptionError:
            self.ops["cut_refused"] += 1

    def op_challenge(self) -> None:
        lines = self._npc_lines()
        if not lines:
            return
        ev = lines[-1] if self.rng.random() < 0.7 else self.rng.choice(lines)
        res = self.eng.challenge_line(ev.id, self.rng.choice(("", "він цього не знає")))
        self.ops["challenge_" + res.verdict] += 1

    def op_model_error(self) -> None:
        last = self.eng.last_world_output()
        if last is None:
            return
        try:
            self.eng.model_error(last.id, f"не так {self.rng.choice(WORDS)}")
        except RuntimeError as e:  # the old output is put back; the app shows the message
            if "could not be" not in str(e):
                raise
            self.failures["regeneration_refused"] += 1

    def op_state(self) -> None:
        """A change the extractor cannot write: a timed effect, or a new container with content."""
        r, eng = self.rng, self.eng
        who = r.choice(list(eng.scene.present) or [PLAYER])
        try:
            eng.apply_state_change(StateChange(
                who, INTERNAL, "add", f"чари {r.choice(WORDS)}", r.random() < 0.5,
                until=eng.scene.time + r.randint(1, 600)))
        except StateError:
            pass

    def op_world(self) -> None:
        world: World | None = self.camp.world
        if world is None:
            self.eng.advance_offscreen(self.rng.randint(1, 3000))
            return
        r = self.rng
        self.eng._settle_for_next_turn()
        what = r.choice(("go", "go", "wait", "wait", "skip"))
        if what == "go":
            world.go_to(r.choice([p for p in world.map.places]))
        elif what == "wait":
            world.wait(r.choice((5, 60, 600, 1500)))
        else:
            world.skip_days(r.randint(2, 4))

    def op_reopen(self) -> None:
        self.eng.settle()
        before = live_view(self.eng)
        shown = self.camp.transcript()
        self.eng.close()
        self.camp = self.opened.opener(False)
        after = live_view(self.eng)
        if before != after:
            raise Violation("reopened campaign differs: " + diff_views(before, after))
        again = self.camp.transcript()
        if len(shown) != len(again) or shown != again:
            raise Violation("the reopened transcript differs: "
                            f"{[x for x in shown if x not in again][:2]} / "
                            f"{[x for x in again if x not in shown][:2]}")

    OPS = (("turn", 60), ("cut", 8), ("challenge", 6), ("model_error", 6), ("state", 4),
           ("world", 5), ("reopen", 3))

    def step(self) -> None:
        name = self.rng.choices([o for o, _ in self.OPS], [w for _, w in self.OPS])[0]
        if name == "turn":
            self.turn += 1
        self.ops[name] += 1
        self.history.append(name)
        born = set(self.markers.origin)
        eng = self.eng
        first_event = self.last_event()
        self.provider.state = eng.live.snapshot()
        time_before = eng.scene.time
        try:
            getattr(self, "op_" + name)()
        except CampaignEnded:
            self.failures["CampaignEnded"] += 1
        except (ProviderError, ExtractionRejected, JudgeError) as e:
            self.failures[type(e).__name__] += 1
        else:
            if self.eng.scene.time < time_before:
                raise Violation(f"in-world time went back: {time_before} -> {self.eng.scene.time}")
        if self.eng.slow_failure is not None:
            err, self.eng.slow_failure = self.eng.slow_failure, None
            if not isinstance(err, (ProviderError, ExtractionRejected, JudgeError)):
                raise Violation(f"the slow lane failed with {err!r}") from err
            self.failures["slow:" + type(err).__name__] += 1
        self.verify(born, first_event)

    def last_event(self) -> int:
        return self.eng.conn.execute("SELECT COALESCE(MAX(id), 0) FROM events").fetchone()[0]

    def verify(self, born: set[str], first_event: int) -> None:
        eng = self.eng
        eng.settle()
        check_log(eng)
        check_state(eng)
        if name := [c for c, v in eng.live.snapshot().items()
                    for el in v.values() if el.until is not None and el.until <= eng.scene.time
                    and self.camp.world is not None and self.history[-1] in ("turn", "world")]:
            raise Violation(f"a timed effect outlived its time: {name}")
        self.check.prompts(eng, born, first_event)
        if threading.active_count() > 40:
            raise Violation(f"threads pile up: {[t.name for t in threading.enumerate()][:20]}")
        if len(self.history) % 10 == 0:
            self.check_resources()

    def check_resources(self) -> None:
        if not Path("/proc/self/fd").exists():
            return  # open files are counted on Linux only
        links = []
        for f in Path("/proc/self/fd").iterdir():
            try:
                link = os.readlink(f)
            except OSError:
                continue
            if link.startswith(str(self.root)) and link.endswith("campaign.db"):
                links.append(link)
        if len(links) > 3:
            raise Violation(f"database connections pile up: {len(links)}")

    def growth(self) -> dict[str, float]:
        """Largest prompt per role in the last quarter of the run over the second quarter."""
        out = {}
        n = max(self.turn, 1)
        for role, seen in self.sizes.items():
            a = [s for t, s in seen if n * 0.25 < t <= n * 0.5]
            b = [s for t, s in seen if t > n * 0.75]
            if a and b:
                out[role] = round(sorted(b)[int(len(b) * 0.9)] / max(sorted(a)[int(len(a) * 0.9)], 1), 2)
        a = sorted(s for t, s in self.times if n * 0.25 < t <= n * 0.5)
        b = sorted(s for t, s in self.times if t > n * 0.75)
        if a and b:
            out["turn_time"] = round(b[len(b) // 2] / max(a[len(a) // 2], 1e-6), 2)
        return out

    def report(self) -> dict[str, Any]:
        return {"seed": self.seed, "start": self.start, "mode": self.mode, "turns": self.turn,
                "steps": len(self.history), "events": len(self.eng.log.active()),
                "ops": dict(self.ops), "failures": dict(self.failures),
                "growth": self.growth(),
                "max_prompt": {r: max(s for _, s in v) for r, v in self.sizes.items()}}


# -- the app: Game, with its threads ------------------------------------------------------------

class GameSoak(Soak):
    def __init__(self, *a: Any, **kw: Any) -> None:
        kw["mode"] = "game"
        super().__init__(*a, **kw)
        self.game = self._new_game()
        # the turn's thread logs what it could not tell the player (a failure after the turn was
        # told, e.g. in the views): no thread hook sees it
        self.app_log = logging.Handler(logging.ERROR)
        self.app_log.emit = lambda r: self.thread_errors.append(  # type: ignore[method-assign]
            logging.Formatter().format(r))
        logging.getLogger("app.game").addHandler(self.app_log)

    def _new_game(self) -> Game:
        first = [self.camp]

        def open_campaign_(new: bool):  # type: ignore[no-untyped-def]
            if first:
                return first.pop()
            return self.opened.opener(new)
        return Game(open_campaign_, pace=0.0)

    def _idle(self) -> None:
        g = self.game
        g.wait_idle(30)
        if g.running or g.phase != "idle" or g.challenging or g.building:
            raise Violation(f"stuck: running={g.running} phase={g.phase} "
                            f"challenging={g.challenging} building={g.building}")

    def _errors(self, after: int) -> None:
        for e in self.game.events_after(after):
            if e["type"] == "error" and e["detail"] not in (
                    "ProviderError", "ExtractionRejected", "JudgeError", "CampaignEnded"):
                raise Violation(f"a turn failed with {e['detail']}: {e['message']}")
            if e["type"] in ("error", "retract"):
                self.failures[e["type"]] += 1

    def gop_turn(self) -> None:
        g, r = self.game, self.rng
        seq = g.seq
        g.pace = g.base_pace = 0.0005 if r.random() < 0.4 else 0.0
        text = self.text()
        if not text.strip():
            return
        old = {e.id for e in self.eng.log.active([NARRATION])}
        g.start_turn(text)
        roll = r.random()
        if roll < 0.35:  # cut in while it runs
            time.sleep(r.random() * 0.03)
            what = r.choice(("interrupt", "interrupt", "new_turn", "skip", "correct", "hide",
                             "new_campaign", "views"))
            self.ops["while_running_" + what] += 1
            try:
                if what == "interrupt":
                    self.ops["interrupted_" + g.interrupt(any_phase=r.random() < 0.3)] += 1
                elif what == "new_turn":
                    g.start_turn(self.text().strip() or "ну?")
                elif what == "skip":
                    g.skip()
                elif what == "correct":
                    g.challenge(self.rng.randint(1, 50))
                elif what == "hide":
                    g.set_visible(False)
                    time.sleep(0.01)
                    g.state()
                    g.set_visible(True)
                elif what == "new_campaign":
                    g.reset(True, opener=lambda _n: (_ for _ in ()).throw(Busy("no")))
                else:
                    g.state(), g.panel(), g.people(), g.places(), g.suggestions(), g.cast()
                    g.knowledge()
            except (Busy, Ended, Refused, ValueError, KeyError):
                self.ops["refused"] += 1
        try:
            self._idle()
        finally:
            g.set_visible(True)
        self._errors(seq)
        if roll >= 0.35:  # nobody pressed ✋: every narration was delivered whole
            short = [e.id for e in self.eng.log.active([NARRATION])
                     if e.id not in old and e.payload.get("interrupted")]
            if short:
                raise Violation(f"narration {short} was kept as cut, but nobody cut it")

    def gop_cut(self) -> None:
        g = self.game
        tail = g.transcript[-1] if g.transcript else {}
        if "event" not in tail:
            return
        try:
            g.cut(tail["event"], self.rng.randint(0, len(tail.get("text", "").split()) + 1))
        except (ValueError, Refused):
            self.ops["cut_refused"] += 1

    def gop_challenge(self) -> None:
        lines = [e for e in self.game.transcript if e["kind"] == "npc" and "event" in e]
        if not lines:
            return
        ev = lines[-1] if self.rng.random() < 0.7 else self.rng.choice(lines)
        # any line on the page can be asked about: a refusal here is an error
        out = self.game.challenge(ev["event"], "він цього не знає")
        self.ops["challenge_" + out["verdict"]] += 1

    def gop_model_error(self) -> None:
        page = self.game.transcript
        told = [e for e in page[1:] if e["kind"] in ("player", "narr", "npc", "npc_act")]
        if not told or told[-1]["kind"] == "player":  # nothing of the world since the player
            return
        try:  # the last thing on the page can always be marked
            self.game.model_error(told[-1]["event"], "не так")
        except RuntimeError as e:
            if "could not be" not in str(e):
                raise
            self.failures["regeneration_refused"] += 1

    def gop_rate(self) -> None:
        world = [e for e in self.game.transcript if e["kind"] in ("narr", "npc")
                 and e.get("event") is not None]
        if world:
            e = self.rng.choice(world)
            self.game.rate(e["event"], e["kind"], self.rng.choice(("up", "down")), "ні")

    def gop_views(self) -> None:
        g = self.game
        state = g.state()
        g.people(), g.places(), g.ratings()
        g.suggestions(more=self.rng.random() < 0.5)
        json.dumps([state, g.knowledge(), g.debug], ensure_ascii=False)

    def gop_reopen(self) -> None:
        self._idle()
        before = live_view(self.eng)
        live = self.game.transcript
        self.eng.close()
        self.camp = self.opened.opener(False)
        after = live_view(self.eng)
        if before != after:
            raise Violation("reopened campaign differs: " + diff_views(before, after))
        again = self.camp.transcript()
        a, b = _story(live), _story(again)
        if a != b:
            raise Violation("the reopened transcript differs: "
                            f"live only {[x for x in a if x not in b][:3]} / "
                            f"rebuilt only {[x for x in b if x not in a][:3]}")
        self.game = self._new_game()

    GOPS = (("turn", 60), ("cut", 10), ("challenge", 6), ("model_error", 8), ("rate", 3),
            ("views", 8), ("reopen", 3))

    def step(self) -> None:
        name = self.rng.choices([o for o, _ in self.GOPS], [w for _, w in self.GOPS])[0]
        if name == "turn":
            self.turn += 1
        self.ops[name] += 1
        self.history.append(name)
        born = set(self.markers.origin)
        self._idle()
        first_event = self.last_event()
        self.provider.state = self.eng.live.snapshot()
        time_before = self.eng.scene.time
        ok = False
        t0 = time.monotonic()
        try:
            getattr(self, "gop_" + name)()
            ok = True
        except (Ended, CampaignEnded):
            self.failures["Ended"] += 1
        except (ProviderError, ExtractionRejected, JudgeError) as e:
            self.failures[type(e).__name__] += 1
        if name == "turn":
            self.times.append((self.turn, time.monotonic() - t0))
        self._idle()
        if ok and name != "turn" and self.eng.scene.time < time_before:
            raise Violation(f"in-world time went back: {time_before} -> {self.eng.scene.time}")
        self.verify(born, first_event)
        screen = [str(e.get("text", "")) for e in self.game.transcript if e["kind"] != "player"]
        screen += [c["text"] for c in self.game.panel()["chips"]] + self.game.panel()["prose"]
        screen += [k for p in self.game.people() for k in p["known"]]
        self.check.shown(self.eng, "\n".join(screen), "the screen", born)
        if self.thread_errors:
            raise Violation(f"uncaught in a thread: {self.thread_errors[0]}")


def _story(transcript: list[dict]) -> list[tuple]:
    """The page: what the player said and what was told to them, without labels (names are learned
    later)."""
    return [(e["kind"], e.get("event") if e["kind"] != "player" else None,
             " ".join(str(e.get("text")).split()), bool(e.get("cut")))
            for e in transcript if e["kind"] != "intro"]


def run(seed: int, turns: int, start: str = "default", mode: str = "engine",
        root: Path | None = None, **kw: Any) -> dict[str, Any]:
    """One session of `turns` player turns. Raises Violation (or the uncaught exception) with the
    seed and the last operations."""
    with tempfile.TemporaryDirectory() as tmp:
        cls = GameSoak if mode == "game" else Soak
        s = cls(seed, start, Path(root or tmp), **kw)
        old_hook = threading.excepthook
        threading.excepthook = lambda a: s.thread_errors.append(
            "".join(traceback.format_exception(a.exc_type, a.exc_value, a.exc_traceback)))
        try:
            while s.turn < turns:
                s.step()
                if s.thread_errors:
                    raise Violation(f"uncaught in a thread: {s.thread_errors[0]}")
                if s.eng.ended:
                    break
            return s.report()
        except Exception as e:
            e.add_note(f"soak seed={seed} start={start} mode={mode} turn={s.turn} "
                       f"step={len(s.history)} last ops={s.history[-6:]}")
            raise
        finally:
            threading.excepthook = old_hook
            if mode == "game":
                s.game.wait_idle(10)
                logging.getLogger("app.game").removeHandler(s.app_log)
            s.eng.close()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m tests.soak", description=__doc__)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--seeds", type=int, default=1, help="how many seeds, from --seed on")
    ap.add_argument("--turns", type=int, default=100)
    ap.add_argument("--start", choices=(*STARTS, "cycle"), default="cycle")
    ap.add_argument("--mode", choices=("engine", "game"), default="engine")
    ap.add_argument("--faults", type=float, default=0.02, help="share of model calls that fail")
    ap.add_argument("--judge-errors", type=float, default=0.0)
    ap.add_argument("--death", type=float, default=0.0)
    a = ap.parse_args(argv)
    sys.path.insert(0, str(ROOT))
    from harness import policy
    policy.set_catalog(json.loads((ROOT / "tests" / "fixtures" / "catalog.json").read_text()))
    bad = 0
    for seed in range(a.seed, a.seed + a.seeds):
        start = STARTS[seed % len(STARTS)] if a.start == "cycle" else a.start
        t0 = time.monotonic()
        try:
            rep = run(seed, a.turns, start, a.mode, faults=a.faults,
                      judge_errors=a.judge_errors, death=a.death)
        except Exception:
            bad += 1
            traceback.print_exc()
            continue
        rep["seconds"] = round(time.monotonic() - t0, 1)
        print(json.dumps(rep, ensure_ascii=False), flush=True)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
