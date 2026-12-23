"""Game session robustness: a failing turn thread, a hidden page (hardening)."""
from __future__ import annotations

import tempfile

from starlette.testclient import TestClient

from app.game import Game
from app.server import create_app
from app.stacks import fake_stack
from app.tests.test_app import _no_local_character_file, make  # noqa: F401 - autouse fixture
from app.vizima import open_vizima
from harness.world.places import Place


def test_a_turn_that_fails_before_the_engine_runs_does_not_lock_the_game(monkeypatch):
    g = make()

    def boom():
        raise OSError("disk full")

    monkeypatch.setattr(g.eng, "_settle_for_next_turn", boom)
    g.start_turn("Привіт.")
    g.wait_idle()
    errors = [e for e in g.events_after(0) if e["type"] == "error"]
    assert g.phase == "idle" and errors and errors[0]["text"] == "Привіт."
    monkeypatch.undo()
    g.start_turn("Ще раз.", wait=2)
    g.wait_idle()
    assert [t["text"] for t in g.transcript if t["kind"] == "player"] == ["Ще раз."]


def test_sending_a_turn_wakes_a_world_paused_by_a_hidden_page():
    g = make()
    c = TestClient(create_app(g))
    c.post("/api/presence", json={"visible": False})  # e.g. the phone went to the background
    assert c.post("/api/turn", json={"text": "Привіт."}).status_code == 202  # from the laptop
    g.wait_idle(5)
    assert not g.running and g.transcript[-1]["kind"] != "intro"


def test_the_places_list_survives_a_place_added_by_the_running_turn(monkeypatch):
    """The request thread reads the map while a turn may add a place to it (a trip somewhere
    new): the list is not a 500."""
    stack = fake_stack()
    root = tempfile.mkdtemp(prefix="harness-places-")
    g = Game(lambda new: open_vizima(stack, root=root, new=new, canon_db=False), pace=0)
    wmap = g.camp.world.map
    real = wmap.minutes

    def while_the_turn_adds_one(a, b):
        if "млин" not in wmap.places:
            wmap.add_place(Place("млин", "млин"))
        return real(a, b)

    monkeypatch.setattr(wmap, "minutes", while_the_turn_adds_one)
    assert g.places()
