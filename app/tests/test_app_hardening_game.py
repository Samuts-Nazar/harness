"""Game session robustness: a failing turn thread, a hidden page (hardening)."""
from __future__ import annotations

from app.tests.test_app import _no_local_character_file, make  # noqa: F401 - autouse fixture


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
