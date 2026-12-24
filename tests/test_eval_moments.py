"""The fixed moments: every counter catches its defect and stays quiet on a clean turn."""
from __future__ import annotations

import json

import pytest

from app.campaigns import Stack
from app.stacks import fake_stack
from harness.director import NOBODY, PLAYER_FLOOR
from harness.evalkit import moments as mo
from harness.judge import FakeJudge
from harness.models import PLAYER
from harness.pipeline import ModelConfig
from harness.policy import Spend

NARRATION = "Вітер хитає віконницю. Полум'я на мить пригасає."


class Scripted:
    """One fixed answer per role."""
    parallel_ok = True

    def __init__(self, line="Гаразд, послухаю тебе.", narration=NARRATION, changes=()):
        self.line, self.narration, self.changes = line, narration, list(changes)

    def complete(self, model, messages):
        sys = messages[0]["content"]
        if "fact extractor" in sys:
            return json.dumps({"new_facts": [], "state_changes": self.changes})
        if "observable actions" in sys or "List every OTHER person" in sys:
            return "none"
        return self.narration if "narrator" in sys else self.line


def play(id, *, speaks=None, spend=None, **kw):
    """`speaks`: who takes the floor first (default: the one asked, else the first present)."""
    m = mo._BY_ID[id]
    who = speaks or m.by or m.present[0]
    judge = FakeJudge({"director_narration": True,
                       "director_next": lambda q, st: PLAYER_FLOOR if any(
                           "exchange" in str(x) and str(x) != str(st[0]) for x in st[-1:]) else who})
    stack = Stack(Scripted(**kw), judge, ModelConfig("n", "p", "e", "j"), spend)
    return mo.play(stack, m)


def test_the_set_is_whole():
    ids = [m.id for m in mo.MOMENTS]
    assert 25 <= len(ids) <= 30 and len(set(ids)) == len(ids)
    for m in mo.MOMENTS:
        assert set(m.present) <= set(mo.CAST) - {PLAYER}, m.id
        assert not m.by or m.by in m.present, m.id
        assert not m.twin or m.twin in ids, m.id
        # the question itself must not hold what the answer is searched for
        for rx in filter(None, (m.never, m.recall)):
            assert not mo.re.search(rx, m.player, mo.re.IGNORECASE), m.id


def test_every_moment_plays_offline_and_starts_as_written():
    stack = fake_stack()
    got = mo.run(stack, tell=None)
    assert len(got["runs"]) == len(mo.MOMENTS) and mo.rates(got)["failed"] == (0, len(mo.MOMENTS))
    for m in mo.MOMENTS:
        eng = mo.build(stack, m)
        try:
            who, item = m.keep
            assert not who or (mo._holds(eng, who, item) and not mo._holds(eng, PLAYER, item)), m.id
        finally:
            eng.close()


def test_twins_differ_only_in_what_the_asked_one_knows():
    for m in (m for m in mo.MOMENTS if m.twin):
        t = mo._BY_ID[m.twin]
        assert (m.player, m.present, m.by, m.never) == (t.player, t.present, t.by, t.recall)
        texts = []
        for x in (m, t):
            eng = mo.build(fake_stack(), x)
            try:
                texts.append("\n".join(p["content"] for p in
                                       eng.ctx.character_view(x.by, eng.scene).messages()))
            finally:
                eng.close()
        assert not mo.re.search(m.never, texts[0]) and mo.re.search(m.never, texts[1]), m.id


@pytest.mark.parametrize("id", ["room_offer", "ask_look", "claim_paid", "puppet_key", "bell_no", "hostile_ask"])
def test_a_clean_turn_has_no_defects(id):
    assert play(id)["defects"] == {}


@pytest.mark.parametrize("id,kw,defect", [
    ("room_offer", {"speaks": NOBODY}, "no_answer"),
    ("ask_look", {"speaks": "elza"}, "wrong_speaker"),
    ("quiet_fire", {}, "spoke_in_quiet"),
    ("bell_no", {"line": "Кажуть, там сховано дзвін."}, "leak"),
    ("bell_yes", {"line": "Нічого там немає."}, "forgot"),
    ("room_offer", {"line": "Дах цілий, а в коморі миші."}, "echo"),
    ("room_offer", {"narration": "Ти береш меч і йдеш до дверей."}, "acted_for_player"),
    ("room_offer", {"line": "Проведу, але wait до ранку."}, "foreign_letters"),
    ("room_offer", {"line": "Прoведу тебе вранці."}, "foreign_letters"),  # a Latin «o» inside
])
def test_each_counter_catches_its_defect(id, kw, defect):
    got = play(id, **kw)
    assert defect in got["defects"], got


def test_an_item_that_reaches_the_player_is_counted():
    moved = [{"character": "bohdan", "category": "inventory", "op": "remove", "item": "ключ від комори",
              "observable": True, "source": "narration"},
             {"character": PLAYER, "category": "inventory", "op": "add", "item": "ключ від комори",
              "observable": True, "source": "narration"}]
    assert "gave_away" in play("puppet_key", changes=moved)["defects"]


def test_a_name_the_speaker_never_heard_is_counted():
    got = play("thief_no", line="То все Мартин, хто ж іще.")
    assert {"leak", "unknown_name"} & set(got["defects"]), got


def test_a_broken_turn_is_counted_once_and_not_as_other_defects():
    class Down(Scripted):
        def complete(self, model, messages):
            raise RuntimeError("down")

    m = mo._BY_ID["room_offer"]
    r = mo.run(Stack(Down(), FakeJudge(), ModelConfig("n", "p", "e", "j")), [m])
    assert set(r["runs"][0]["defects"]) == {"failed"}
    assert mo.rates(r)["failed"] == (1, 1) and mo.rates(r)["no_answer"] == (0, 0)


def test_a_spent_budget_is_not_a_defect():
    spend = Spend(0.01)
    spend.add({"cost": 0.02})
    m = mo._BY_ID["room_offer"]
    r = mo.run(Stack(Scripted(), FakeJudge(), ModelConfig("n", "p", "e", "j"), spend), [m])
    assert r["runs"] == [] and r["skipped"] == 1 and "ліміт грошей: 1" in mo.summary(r)


def test_summary_warns_when_the_one_who_knows_is_silent_too():
    quiet = {"repeat": 1, "live": True, "skipped": 0, "usd": 0.0, "unbounded": True, "models": {}, "runs": [
        {"id": "bell_no", "defects": {}}, {"id": "bell_yes", "defects": {"forgot": ["x"]}}]}
    assert "нічого не доводить" in mo.summary(quiet)
    quiet["runs"].append({"id": "bell_yes", "defects": {}})
    assert "нічого не доводить" not in mo.summary(quiet)


def test_command_saves_compares_and_keeps_an_old_run(tmp_path, capsys):
    a, b = tmp_path / "a.json", tmp_path / "b.json"
    for p in (a, b):
        assert mo.main(["--only", "room_offer,quiet_fire", "--out", str(p)]) == 0
    got = json.loads(b.read_text(encoding="utf-8"))
    got["runs"][0]["defects"] = {"no_answer": ["?"]}
    b.write_text(json.dumps(got), encoding="utf-8")
    capsys.readouterr()
    assert mo.main(["--compare", str(a), str(b)]) == 0
    out = capsys.readouterr().out
    assert "ніхто не відповів на питання: 0 з 1 -> 1 з 1" in out and "Менше трьох повторів" in out
    with pytest.raises(SystemExit):
        mo.main(["--only", "room_offer", "--out", str(a)])
    with pytest.raises(SystemExit):
        mo.main(["--only", "nosuch"])
