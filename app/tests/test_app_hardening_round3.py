"""Third hardening round: what fails after the player is free never costs the turn or the final
screen; the saved game survives a stop and a damaged file."""
from __future__ import annotations

import os
import time

import pytest
from starlette.testclient import TestClient

from app import __main__ as app_main, newgame, stacks
from app.server import create_app
from app.stacks import FACTS, FakeUk, fake_stack
from app.tests.test_newgame import MINIMAL
from app.tests.test_app import _no_local_character_file, make  # noqa: F401 - autouse fixture
from harness.npcgen import NAMES, NORTHERN
from harness.outcome import CHARACTER_DEATH
from harness.providers import ProviderError


def _types(g):
    return [e["type"] for e in g.events_after(0) if e["type"] in (
        "turn_done", "settled", "ended", "error", "retract", "suggestions")]


def _boom(*_a, **_k):
    raise RuntimeError("no view")


def _play(g, text="Привіт."):
    g.start_turn(text)
    g.wait_idle()


@pytest.mark.parametrize("view", ["_compute_panel", "_compute_cast", "_compute_known",
                                  "_save_debug"])
def test_a_view_that_fails_after_the_turn_was_told_still_settles_it(monkeypatch, view):
    g = make()
    _play(g)
    monkeypatch.setattr(g, view, _boom)
    if view == "_compute_cast":  # it also names a new speaker while the turn runs: not this case
        monkeypatch.setattr(g, "_note_speaker", lambda cid: g.camp.tok(cid))
    mark = g.seq
    _play(g, "Ще раз.")
    got = [e for e in g.events_after(mark) if e["type"] in ("settled", "error", "retract")]
    assert [e["type"] for e in got] == ["settled"] and got[0]["panel"]["chips"]


def test_the_final_screen_comes_even_when_a_view_fails(monkeypatch):
    g = make()
    settle = g.eng.settle

    def dies():
        done = settle()
        if done:  # the slow lane of this turn
            g.eng._event(CHARACTER_DEATH, ["player"], {"text": "Рагнар dies: впав."})
        return done

    monkeypatch.setattr(g.eng, "settle", dies)
    monkeypatch.setattr(g, "_compute_known", _boom)
    _play(g)
    assert _types(g)[-2:] == ["settled", "ended"]
    assert g.events_after(0)[-1]["chronicle"][-1]["kind"] == "death"


def test_a_correction_that_was_made_is_not_reported_as_failed_when_a_view_fails(monkeypatch):
    g = make()
    _play(g)
    line = g.transcript[-1]
    monkeypatch.setattr(g, "_compute_known", _boom)
    out = g.model_error(line["event"], "занадто довго")
    assert out["regenerated"] and g.transcript[-1]["event"] == out["new_event"]


@pytest.mark.parametrize("role", ["translate", "turn assistant"])
def test_an_unavailable_translator_or_assistant_costs_nothing(role):
    class Down(FakeUk):
        def complete(self, model, messages):
            if role in messages[0]["content"]:
                raise ProviderError("down")
            return super().complete(model, messages)

    stack = fake_stack()
    stack.provider = Down()
    g = make(stack=stack)
    _play(g)
    assert _types(g)[:2] == ["turn_done", "settled"] and "error" not in _types(g)
    assert g.panel()["chips"] and [t["kind"] for t in g.transcript][-1] == "npc"


# -- a stop right after a reply --------------------------------------------------------------------
class _SlowRecords(FakeUk):
    """The slow lane's call takes a moment, as with a real model."""

    def complete(self, model, messages):
        if "fact extractor" in messages[0]["content"]:
            time.sleep(0.6)
        return super().complete(model, messages)


def _wait_for(done):
    end = time.monotonic() + 10
    while not done():
        assert time.monotonic() < end
        time.sleep(0.005)


def _records(eng):
    return [r["content"] for r in eng.conn.execute("SELECT content FROM facts")]


def test_stopping_the_server_just_after_a_reply_keeps_that_turns_facts(tmp_path):
    stack = fake_stack()
    stack.provider = _SlowRecords()
    g = make(stack=stack, root=tmp_path)
    with TestClient(create_app(g)) as c:
        c.post("/api/turn", json={"text": "Привіт."})
        _wait_for(lambda: g.phase == "idle")
        assert g.running, "the slow lane is still running"
    assert not g.running
    assert FACTS[0] in _records(make(root=tmp_path).eng)


def test_stopping_the_server_during_a_reply_keeps_what_was_told(tmp_path):
    g = make(pace=0.05, root=tmp_path)
    with TestClient(create_app(g)) as c:
        c.post("/api/turn", json={"text": "Привіт."})
        _wait_for(lambda: g.phase == "speaking")
        c.post("/api/presence", json={"visible": False})  # nobody is looking: it must still stop
    told = [(t["kind"], t["text"]) for t in g.transcript]
    assert told[-1][0] == "npc" and g.transcript[-1]["cut"]
    again = make(root=tmp_path)
    assert [(t["kind"], t["text"]) for t in again.transcript] == told
    assert FACTS[0] in _records(again.eng)


# -- a damaged saved game -------------------------------------------------------------------------
def _garbage(db):
    db.write_bytes(b"\x07not a database" * 400)


def _broken_pages(db):
    raw = bytearray(db.read_bytes())
    raw[8192:8192 + 6 * 4096] = b"\xa5" * (6 * 4096)
    db.write_bytes(raw)


def _cut_short(db):
    db.write_bytes(db.read_bytes()[:20000])


def _emptied(db):
    db.write_bytes(b"")


@pytest.mark.parametrize("damage", [_garbage, _broken_pages, _cut_short, _emptied])
def test_a_damaged_saved_game_is_named_and_left_as_it_is(tmp_path, monkeypatch, damage):
    g = make(root=tmp_path)
    _play(g)
    g.close()
    name = g.camp.name
    db = tmp_path / name / "campaign.db"
    damage(db)
    before = db.read_bytes()
    monkeypatch.setattr(app_main.uvicorn, "run", lambda *a, **k: None)
    with pytest.raises(SystemExit) as stop:
        app_main.main(["--campaign", "inn", "--campaigns", str(tmp_path)])
    assert str(db) in str(stop.value) and "не змінено" in str(stop.value)
    assert db.read_bytes() == before
    assert (tmp_path / "current.txt").read_text(encoding="utf-8") == name


def test_a_package_game_in_a_folder_with_an_odd_name_continues_as_itself(tmp_path):
    """The kind of a saved game was read through a URI in which «#», «?» and «%» mean something."""
    root = tmp_path / ("ігри #1 100%20" + ("" if os.name == "nt" else "?"))  # Windows allows no ? in a name
    root.mkdir()
    stack = fake_stack()
    camp = newgame.open_package(stack, newgame.parse(MINIMAL), root=root, canon_db=False)
    camp.engine.close()
    assert newgame.kind_of(camp.name, root) == newgame.KIND


# -- game packages, read line by line -------------------------------------------------------------
def test_a_made_up_player_name_is_not_one_the_package_gives_somebody(tmp_path):
    """Without `player.name` the name comes from the tables, and it could be the name of a person
    in `who_is_here`: the start then failed with a message about a canon moment."""
    names = NAMES[NORTHERN][0][:6]
    pkg = newgame.parse(MINIMAL + "start:\n  who_is_here:\n"
                        + "".join(f"    - {{name: {n}, role: ткач}}\n" for n in names))
    for seed in range(12):
        assert newgame._player_name(pkg, f"game-{seed}") not in names


@pytest.mark.parametrize("written, minute", [("20", 1200), ("0", 0), ("7", 420), ("20:00", 1200),
                                             ("0:20", 20), ("\"20:30\"", 1230)])
def test_an_hour_written_as_a_plain_number_is_an_hour(written, minute):
    assert newgame.parse(MINIMAL + f"start: {{time: {written}}}\n").data["start"]["time"] == minute


def test_a_plain_number_that_is_no_hour_is_refused():
    with pytest.raises(newgame.PackageError):
        newgame.parse(MINIMAL + "start: {time: 45}\n")


def test_a_thing_both_in_the_look_and_in_the_inventory_does_not_stop_the_start(tmp_path, monkeypatch):
    monkeypatch.setitem(stacks.LOOKS, "observable", [{"category": "clothing", "item": "leather coat"}])
    pkg = newgame.parse(MINIMAL + "  inventory:\n    - {name: leather coat, where: worn, notes: old}\n")
    camp = newgame.open_package(fake_stack(), pkg, root=tmp_path, canon_db=False)
    mine = [e for e in camp.engine.live.snapshot()["player"].values() if e.item == "leather coat"]
    assert [e.id for e in mine] == ["item:leather-coat"]
