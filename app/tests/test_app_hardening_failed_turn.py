"""A failed turn on the page: the clock and the people go back with it."""
from __future__ import annotations

import tempfile

import pytest

from app.campaigns import open_campaign
from app.game import Game
from app.stacks import fake_stack
from app.tests.test_app import _no_local_character_file, make  # noqa: F401 - autouse fixture
from app.tests.test_app_client import NODE, PANEL, run
from harness.models import CharacterProfile
from harness.world.clock import MOVE_TAG
from harness.world.places import Place, WorldMap
from harness.world.world import World


def travelling():
    stack = fake_stack()

    def opener(new):
        camp = open_campaign(stack, root=tempfile.mkdtemp(prefix="harness-fail-"), new=new)
        eng, m = camp.engine, WorldMap()
        m.add_place(Place("inn", eng.scene.location))
        m.add_place(Place("pier", "пристань"), {"inn": 30})
        eng.profiles["fisher"] = CharacterProfile("fisher", "Микула", "Рибалка.",
                                                  appearance="рибалка")
        camp.world = World(eng, m, collectives=[], cast={"fisher": "pier"})
        return camp

    g = Game(opener, pace=0)
    judge = g.eng.judge
    inner = getattr(judge, "inner", judge)
    inner.rules[MOVE_TAG] = "pier"
    return g


@pytest.mark.parametrize("role", ["narrator", "fact extractor"])
def test_the_clock_the_people_and_the_place_are_as_before_a_failed_trip(monkeypatch, role):
    g = travelling()
    before = g.state()["clock"], g.cast(), g.places()
    provider = g.eng.provider
    real = provider.complete

    def fail(model, messages):
        if role in messages[0]["content"]:
            raise RuntimeError("down")
        return real(model, messages)

    monkeypatch.setattr(provider, "complete", fail)
    g.start_turn("Іду на пристань.")
    g.wait_idle()
    last = [e for e in g.events_after(0) if e["type"] in ("error", "retract")]
    assert len(last) == 1 and last[0]["clock"] == before[0]
    assert (g.state()["clock"], g.cast(), g.places()) == before


@pytest.mark.skipif(NODE is None, reason="node is not installed")
@pytest.mark.parametrize("kind", ["error", "retract"])
def test_the_page_puts_the_clock_back(kind):
    got = run({"events": [
        {"type": "turn_start", "turn": 1, "text": "Іду."},
        {"type": "turn_done", "turn": 1, "clock": "пізно", "panel": PANEL, "lines": [],
         "cut_lines": []},
        {"type": kind, "turn": 1, "text": "Іду.", "message": "збій", "clock": "рано"}]})
    assert got["clock"].startswith("рано")
