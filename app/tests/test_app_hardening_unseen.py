"""✋ on a narration: what the player never saw is not in the story, on the page or behind it."""
from __future__ import annotations

import json
import tempfile

import pytest

from app import stacks
from app.campaigns import _text_key
from app.tests.test_app import _no_local_character_file, make  # noqa: F401 - autouse fixture
from app.tests.test_app_hardening_reopen import interrupt_narration, page
from harness.models import NARRATION

TAIL = "На порозі стає жінка в червоному плащі."
TEXT = "Корчма гуде, дим стелиться під стелею. " + TAIL


@pytest.fixture(autouse=True)
def narration(monkeypatch):
    monkeypatch.setattr(stacks, "NARRATIONS", [(TEXT, ())])  # its lister does not read the text


def narrations(g):
    return [e for e in g.eng.log.active([NARRATION])]


@pytest.mark.parametrize("words", [0, 3])
def test_the_engine_keeps_only_what_the_page_showed(monkeypatch, words):
    root = tempfile.mkdtemp(prefix="harness-unseen-")
    g = make(pace=0.02 if words else 0, root=root)
    if words:
        interrupt_narration(g, words)
    else:
        real = g._stream_narration

        def cut_first(text, spoken, stamp):
            g.skip_narration = True
            real(text, spoken, stamp)

        monkeypatch.setattr(g, "_stream_narration", cut_first)
        g.start_turn("Дивлюсь навколо.")
        g.wait_idle()
    shown = [t for k, t in page(g) if k == "narr"]
    assert [e.payload["text"] for e in narrations(g)] == shown and len(shown) == bool(words)
    entry = [e for e in g.transcript if e["kind"] == "narr"]
    assert [e["event"] for e in entry] == [e.id for e in narrations(g)]
    done = [e for e in g.events_after(0) if e["type"] == "turn_done"][-1]
    assert done["narr_lines"] == [e.id for e in narrations(g)]
    told = json.dumps([g.debug["events"], g.chronicle(), g.knowledge(), g.panel()],
                      ensure_ascii=False)
    for part in ("на порозі", "жінка в червоному"):
        assert part not in told.lower(), part
    again = make(root=root)
    assert page(again) == page(g)


def test_a_cut_narration_can_be_marked_as_a_model_error():
    g = make(pace=0.02)
    interrupt_narration(g, 3)
    g.pace = 0
    ev = narrations(g)[-1].id
    assert g.model_error(ev, "Не так.")["regenerated"]


def test_an_old_campaign_with_a_cut_narration_still_shows_what_was_seen():
    """Before, the log held the whole text and a file beside it how much was shown."""
    root = tempfile.mkdtemp(prefix="harness-oldcut-")
    g = make(root=root)
    g.start_turn("Дивлюсь навколо.")
    g.wait_idle()
    ev = narrations(g)[0]
    assert ev.payload["text"] == TEXT
    (g.eng.campaign_dir / "shown_narration.json").write_text(
        json.dumps({str(ev.id): [_text_key(TEXT), 6]}), encoding="utf-8")
    old = make(root=root)
    assert TAIL not in str(page(old)) and "дим стелиться" in str(page(old))
    assert TAIL not in str(old.chronicle()) and "дим стелиться" in str(old.chronicle())
    old.start_turn("Далі.")
    old.wait_idle()
    assert old.phase == "idle" and old.transcript[-1]["kind"] != "intro"


def test_a_cut_ends_one_passage_not_the_next_one_of_the_turn(monkeypatch):
    """✋ on the description, then somebody attacks him: how that ends is a new passage."""
    g = make(pace=0.02)
    real = g.eng.turn

    def turn(text, **kw):
        res = real(text, **kw)
        assert kw["on_narration"]("Клинок падає на підлогу.") == 4
        return res

    monkeypatch.setattr(g.eng, "turn", turn)
    g.start_turn("Дивлюсь навколо.")
    while not any(e["type"] == "narr_word" for e in g.events_after(0)):
        pass
    assert g.interrupt() == "narration"
    g.wait_idle()
    shown = [t for k, t in page(g) if k == "narr"]
    assert len(shown) == 2 and TAIL not in shown[0] and shown[1] == "Клинок падає на підлогу."


def test_a_press_just_as_a_passage_ends_does_not_hide_the_next_one(monkeypatch):
    """The last word is told and the passage is being closed: there is nothing left to cut."""
    g = make(pace=0)
    real, emit = g.eng.turn, g._emit
    pressed = []

    def late(type, **kw):
        emit(type, **kw)
        if type == "narr_end" and not pressed:
            pressed.append(g.interrupt())

    def turn(text, **kw):
        res = real(text, **kw)
        kw["on_narration"]("Клинок падає на підлогу.")
        return res

    monkeypatch.setattr(g.eng, "turn", turn)
    monkeypatch.setattr(g, "_emit", late)
    g.start_turn("Дивлюсь навколо.")
    g.wait_idle()
    assert pressed == ["none"]
    assert [t for k, t in page(g) if k == "narr"] == [TEXT, "Клинок падає на підлогу."]
