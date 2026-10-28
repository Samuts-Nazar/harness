"""Lite harness: one small decision call, then one narrator call, per turn. The decision call also
writes the records of the previous passage. Memory is a plain list of records written by the recorder and retrieved by search; the
last turns are kept verbatim. Nothing is scripted: the start is the player's first message."""
from __future__ import annotations

import json
import re
import sqlite3
import threading
from pathlib import Path
from typing import Iterator

import yaml

HERE = Path(__file__).parent
RECENT_TURNS = 6
RECORDS_FOUND = 8
RECORDS_LATEST = 3
DECIDER_TURNS = 2          # the decision call sees only the last two turns
CARD_FOR_DECIDER = 900     # and the start of the character card

DECIDER_SYSTEM = (
    "You are the decision module of a role-playing game engine. Judge the player's action and say "
    "what the world does. Answer with one JSON object only.")
DECIDER_FORMAT = (
    'Reply with JSON: {"outcome": "works"|"partly"|"fails"|"none", "p": 0..1, "reason": "short", '
    '"speaking": [names of the non-player characters who speak or act this turn], '
    '"present": [names of everyone present after this turn], '
    '"world": "what happens around or off-screen that matters now, or empty", '
    '"time": "when it is now, e.g. morning of day 1", '
    '"records": [{"text": "one fact", "present": [names who saw or heard it], "place": "where"}]}. '
    '"none" means the action is plain talk or movement with nothing at stake. '
    '"p" is the probability that the action succeeds as the player intended. '
    '"records" are the facts that happened in the PREVIOUS passage and the previous action shown '
    'below (short plain Ukrainian sentences, at most 8, including what people said that matters: '
    'who told whom what); leave it empty if there is no previous passage.')
RECORDER_SYSTEM = (
    "You are the memory module of a role-playing game engine. From the passage below, write the "
    "facts that happened, one short plain sentence each, in Ukrainian. Answer with one JSON object only.")
RECORDER_FORMAT = (
    'Reply with JSON: {"records": [{"text": "one fact", "present": [names of those who saw or heard '
    'it], "place": "where"}]}. Only things that actually happened in the passage and the player\'s '
    "action; at most 8 records; include what people said that matters (who told whom what).")


def character_card(path: Path) -> str:
    """The player's file as plain text for the prompt. Anything that is not a recognised key is
    ignored; the inventory becomes a short list by place."""
    d = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    p = d.get("player", d)
    out = []
    if p.get("name"):
        out.append(f"Name: {p['name']}")
    if p.get("description"):
        out.append(str(p["description"]).strip())
    if p.get("appearance"):
        out.append("Looks: " + str(p["appearance"]).strip())
    for key, label in (("knows", "He knows"), ("hidden", "Hidden from others")):
        if p.get(key):
            out.append(label + ": " + "; ".join(map(str, p[key])))
    if p.get("latent"):
        out.append("Unknown to the character himself (only you know it; do not tell him; characters "
                   "with a sense for magic may notice it): " + "; ".join(map(str, p["latent"])))
    inv = p.get("inventory") or []
    if inv:
        by: dict[str, list[str]] = {}
        for it in inv:
            where = str(it.get("where", "worn"))
            note = "; ".join(str(it[k]) for k in ("condition", "notes", "power") if it.get(k))
            by.setdefault(where, []).append(it["name"] + (f" ({note})" if note else ""))
        out.append("Belongings:")
        for where, items in by.items():
            out.append(f"- {where}: " + ", ".join(items))
    return "\n".join(out)


def _stems(text: str) -> list[str]:
    words = re.findall(r"[^\W\d_]{4,}", text.lower())
    seen, out = set(), []
    for w in words:
        s = w[: max(4, len(w) - 2)]
        if s not in seen:
            seen.add(s)
            out.append(s)
    return out[:24]


def _json(raw: str) -> dict | None:
    m = re.search(r"\{.*\}", raw, re.DOTALL)
    if not m:
        return None
    try:
        data = json.loads(m.group(0))
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


class Store:
    def __init__(self, folder: Path) -> None:
        folder.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(folder / "lite.db", check_same_thread=False)
        self.lock = threading.RLock()
        with self.lock:
            self.db.executescript("""
                create table if not exists turns(id integer primary key, action text, text text,
                    judgment text, time text);
                create table if not exists records(id integer primary key, turn integer,
                    text text, place text, present text);
                create virtual table if not exists records_fts using fts5(text, present,
                    content='records', content_rowid='id');
                create table if not exists meta(k text primary key, v text);
            """)
            self.db.commit()

    def add_turn(self, action: str, judgment: str, time: str) -> int:
        with self.lock:
            cur = self.db.execute("insert into turns(action, text, judgment, time) values (?,?,?,?)",
                                  (action, "", judgment, time))
            self.db.commit()
            return int(cur.lastrowid)

    def set_text(self, turn: int, text: str) -> None:
        with self.lock:
            self.db.execute("update turns set text=? where id=?", (text, turn))
            self.db.commit()

    def turns(self, n: int | None = None) -> list[tuple[int, str, str]]:
        with self.lock:
            rows = self.db.execute("select id, action, text from turns order by id").fetchall()
        return rows[-n:] if n else rows

    def add_records(self, turn: int, records: list[dict]) -> None:
        with self.lock:
            for r in records:
                text = str(r.get("text", "")).strip()
                if not text:
                    continue
                present = ", ".join(map(str, r.get("present") or []))
                cur = self.db.execute("insert into records(turn, text, place, present) values (?,?,?,?)",
                                      (turn, text, str(r.get("place", "")), present))
                self.db.execute("insert into records_fts(rowid, text, present) values (?,?,?)",
                                (cur.lastrowid, text, present))
            self.db.commit()

    def find(self, query: str, present: list[str]) -> list[str]:
        """Records that match the words of the query or the names present, plus the latest few."""
        terms = _stems(query + " " + " ".join(present))
        found: list[tuple[int, str, str]] = []
        with self.lock:
            if terms:
                q = " OR ".join(f'"{t}"*' for t in terms)
                try:
                    found = self.db.execute(
                        "select r.id, r.text, r.present from records_fts f join records r on r.id=f.rowid "
                        "where records_fts match ? order by bm25(records_fts) limit ?",
                        (q, RECORDS_FOUND)).fetchall()
                except sqlite3.OperationalError:
                    found = []
            latest = self.db.execute("select id, text, present from records order by id desc limit ?",
                                     (RECORDS_LATEST,)).fetchall()
        merged = {r[0]: r for r in found + latest}
        return [f"{r[1]}" + (f" (були присутні: {r[2]})" if r[2] else "") for r in sorted(merged.values())]

    def last_present(self) -> list[str]:
        with self.lock:
            row = self.db.execute("select v from meta where k='present'").fetchone()
        return json.loads(row[0]) if row else []

    def set_meta(self, k: str, v) -> None:
        with self.lock:
            self.db.execute("insert or replace into meta(k, v) values (?,?)", (k, json.dumps(v, ensure_ascii=False)))
            self.db.commit()

    def get_meta(self, k: str, default=None):
        with self.lock:
            row = self.db.execute("select v from meta where k=?", (k,)).fetchone()
        return json.loads(row[0]) if row else default


class Lite:
    def __init__(self, folder: Path, card: str, provider, models: dict[str, str]) -> None:
        self.store = Store(Path(folder))
        self.card, self.provider, self.models = card, provider, models
        self.rules = (HERE / "rules.md").read_text(encoding="utf-8")
        style = Path(HERE.parent / "worlds/witcher/style.md")
        self.style = style.read_text(encoding="utf-8") if style.exists() else ""
        self.busy = threading.Lock()
        self.stats = {"decide": 0.0, "narrate": 0.0, "turns": 0}  # USD by step

    def _spent(self) -> float:
        sp = getattr(self.provider, "spend", None)
        return float(getattr(sp, "total", 0.0) or 0.0)

    # -- prompts ------------------------------------------------------------------------------
    def _context(self, action: str, recent_n: int = RECENT_TURNS) -> tuple[str, str]:
        present = self.store.get_meta("present", [])
        notes = self.store.find(action, present)
        recent = self.store.turns(recent_n)
        recent_text = "\n\n".join(f"[Player] {a}\n[Narrator] {t}" for _, a, t in recent if t or a)
        now = self.store.get_meta("time", "")
        parts = []
        if now:
            parts.append(f"Now: {now}")
        if present:
            parts.append("Present: " + ", ".join(present))
        parts.append("Notes (facts recorded earlier):\n" + ("\n".join(f"- {n}" for n in notes) or "- (nothing yet)"))
        parts.append("Recent turns:\n" + (recent_text or "(this is the first turn: the player's message sets the start)"))
        return "\n\n".join(parts), recent_text

    def decide(self, action: str) -> dict:
        """One small call: the judgment of the action, who acts, who is present, and the records of
        the previous passage (so the record needs no call of its own)."""
        ctx, _ = self._context(action, DECIDER_TURNS)
        prev = [t for t in self.store.turns(1) if t[2] and t[0] != self.store.get_meta("recorded_turn")]
        prev_text = (f"\n\nPrevious action and passage (write its records):\n[Player] {prev[0][1]}\n"
                     f"[Narrator] {prev[0][2]}") if prev else ""
        user = (f"Player character:\n{self.card[:CARD_FOR_DECIDER]}\n\n{ctx}{prev_text}\n\n"
                f"Player's action:\n{action}\n\n{DECIDER_FORMAT}")
        before = self._spent()
        try:
            raw = self.provider.complete(self.models["decider"], [
                {"role": "system", "content": DECIDER_SYSTEM}, {"role": "user", "content": user}])
        except Exception:  # a failed judgment must not stop the story
            return {"outcome": "none"}
        finally:
            self.stats["decide"] += self._spent() - before
        data = _json(raw) or {"outcome": "none"}
        recs = data.get("records")
        if prev and isinstance(recs, list):
            self.store.add_records(prev[0][0], [r for r in recs if isinstance(r, dict)][:8])
            self.store.set_meta("recorded_turn", prev[0][0])
        return data

    def turn(self, action: str) -> Iterator[str]:
        """Yields the narration as it streams."""
        with self.busy:
            judgment = self.decide(action)
            ctx, _ = self._context(action)
            system = self.rules + "\n\nStyle of the books:\n" + self.style + "\n\nThe player character:\n" + self.card
            verdict = json.dumps({k: judgment.get(k) for k in ("outcome", "p", "reason", "speaking", "world")},
                                 ensure_ascii=False)
            user = (f"{ctx}\n\nPlayer's action:\n{action}\n\nJudgment (honour it): {verdict}\n\n"
                    "Write the next passage in Ukrainian.")
            turn_id = self.store.add_turn(action, verdict, str(judgment.get("time") or ""))
            chunks: list[str] = []
            before = self._spent()
            for c in self.provider.stream(self.models["narrator"], [
                    {"role": "system", "content": system}, {"role": "user", "content": user}]):
                chunks.append(c)
                yield c
            text = "".join(chunks).strip()
            self.stats["narrate"] += self._spent() - before
            self.stats["turns"] += 1
            self.store.set_text(turn_id, text)
            if judgment.get("present"):
                self.store.set_meta("present", [str(x) for x in judgment["present"]])
            if judgment.get("time"):
                self.store.set_meta("time", str(judgment["time"]))

    def history(self) -> list[dict]:
        return [{"action": a, "text": t} for _, a, t in self.store.turns() if a or t]
