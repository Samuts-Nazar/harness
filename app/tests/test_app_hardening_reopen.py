"""A reopened campaign shows the page as the player left it (hardening)."""
from __future__ import annotations

import tempfile
import time

import pytest

from app import newgame
from app.campaigns import open_campaign
from app.game import Game
from app.stacks import fake_stack
from app.vizima import open_vizima
from app.tests.test_app import _no_local_character_file, make  # noqa: F401 - autouse fixture


def page(g):
    return [(e["kind"], e["text"]) for e in g.state()["transcript"]]


def interrupt_narration(g, words: int):
    g.start_turn("Дивлюсь навколо.")
    deadline = time.time() + 10
    while sum(e["type"] == "narr_word" for e in g.events_after(0)) < words and time.time() < deadline:
        time.sleep(0.001)
    assert g.interrupt(any_phase=True) in ("narration", "turn")
    g.wait_idle()


def test_narration_cut_by_the_player_stays_cut_after_reopening():
    """«Said» means delivered to the player: what they never saw is not shown later."""
    root = tempfile.mkdtemp(prefix="harness-cut-")
    g = make(pace=0.02, root=root)
    interrupt_narration(g, 3)
    shown = [t for k, t in page(g) if k == "narr"]
    assert len(shown) == 1 and len(shown[0].split()) < 10, shown
    again = make(root=root)
    assert page(again) == page(g)


def test_narration_cut_before_its_first_word_does_not_appear_after_reopening(monkeypatch):
    root = tempfile.mkdtemp(prefix="harness-cut0-")
    g = make(root=root)
    real = g._stream_narration

    def cut_first(text, spoken, stamp):
        g.skip_narration = True  # ✋ lands just as the narration starts
        real(text, spoken, stamp)

    monkeypatch.setattr(g, "_stream_narration", cut_first)
    g.start_turn("Дивлюсь навколо.")
    g.wait_idle()
    assert "narr" not in [k for k, _ in page(g)]
    again = make(root=root)
    assert page(again) == page(g)


@pytest.mark.parametrize("first,other", [("vizima", "inn"), ("inn", "vizima")])
def test_the_current_campaign_continues_as_what_it_is(first, other):
    """The app restarted with another --campaign: the flag chooses what a new game is, the saved
    one is not continued with the other scene's world, title and intro."""
    stack, root = fake_stack(), tempfile.mkdtemp(prefix="harness-kind-")
    make_ = {"inn": lambda new: open_campaign(stack, root=root, new=new),
             "vizima": lambda new: open_vizima(stack, root=root, new=new, canon_db=False)}

    def app(kind):
        return Game(newgame.opener(stack, root=root, fallback=make_[kind], canon_db=False), pace=0)

    g = app(first)
    g.start_turn("Привіт.")
    g.wait_idle()
    again = app(other)
    assert again.camp.name == g.camp.name
    a, b = g.state(), again.state()
    assert (a["title"], a["transcript"][0], again.places()) == \
        (b["title"], b["transcript"][0], g.places())
