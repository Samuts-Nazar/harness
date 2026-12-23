"""The correction endpoints answer the player: no internal ids, no name the character does not
know (hardening)."""
from __future__ import annotations

from starlette.testclient import TestClient

from app.server import create_app
from app.tests.test_app import _no_local_character_file, make  # noqa: F401 - autouse fixture
from harness.pipeline import Challenge


def played():
    g = make()
    c = TestClient(create_app(g))
    g.start_turn("Що сталося на млині?")
    g.wait_idle()
    return g, c


def test_challenge_answers_without_the_speakers_id_or_the_hidden_name(monkeypatch):
    g, c = played()
    ev = next(e for e in g.transcript if e["kind"] == "npc")["event"]
    monkeypatch.setattr(g.eng, "challenge_line", lambda e, x: Challenge(
        "no_channel", npc="horst", event=e, detail="name: Ельза"))
    body = c.post("/api/challenge", json={"event": ev, "explanation": "не міг"}).text
    assert "no_channel" in body and "horst" not in body and "Ельза" not in body


def test_a_rewritten_gesture_is_answered_as_the_player_sees_it(monkeypatch):
    g, c = played()
    g.transcript.append({"kind": "npc_act", "tok": "x", "label": "жінка", "text": "Киває.",
                         "event": 999})
    monkeypatch.setattr(g.eng, "model_error", lambda e, x: Challenge(
        "model_error", npc="elza", event=e, regenerated=True, new_event=1000,
        text="Ельза киває Горсту."))
    body = c.post("/api/model_error", json={"event": 999, "explanation": "не так"}).text
    assert "elza" not in body and "Ельза" not in body and "Горст" not in body
    assert g.transcript[-1]["text"] in body
