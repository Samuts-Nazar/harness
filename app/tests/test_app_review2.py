"""Found by the second review of the hardening work: the page and the log must agree."""
from __future__ import annotations

from app.tests.test_app import make as open_game
from app.tests.test_app_corrections import _no_local_character_file, last, make  # noqa: F401 - autouse fixture


def test_a_narration_written_again_by_the_check_keeps_its_own_event():
    """The first draft held an NPC's speech and was taken back; the page showed the second draft
    under the number of the first, so it could not be marked as a model error."""
    g, c, stack = make(narration=True)
    stack.judge.rules["narrator_speech"] = [True] + [False] * 20
    g.start_turn("Оглядаюся.")
    g.wait_idle(20)
    stack.judge.rules["narrator_speech"] = False
    assert "narrator_speech_rejected" in [n["kind"] for n in g.eng.devlog]
    narr = last(g, "narr")
    assert g.eng.log.is_active(narr["event"])
    assert g.eng.log.get(narr["event"]).payload["text"].split() == narr["text"].split()
    page = [(e["kind"], e.get("event"), e["text"]) for e in g.transcript if e["kind"] == "narr"]
    again = [(e["kind"], e.get("event"), e["text"]) for e in open_game(root=g.root).transcript
             if e["kind"] == "narr"]
    assert again == page
