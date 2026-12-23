"""Found by the second review of the hardening work: the page and the log must agree."""
from __future__ import annotations

import socket
import subprocess
import sys
import time

import httpx

from app.campaigns import ROOT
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


def test_a_cut_narration_stays_cut_after_a_failed_correction_and_a_reopen():
    """The failed correction writes the narration again under a new number; how much of it the
    player saw was kept under the old one."""
    g, c, stack = make(narration=True)
    real_stream = g._stream_narration

    def three_words(text, spoken, stamp):
        def stop():
            stamp()
            g.skip_narration = len(spoken) >= 2  # ✋ after the third word
        real_stream(text, spoken, stop)

    g._stream_narration = three_words
    stack.judge.rules["director_next"] = "player"
    g.start_turn("*Оглядаюся.*")
    g.wait_idle(20)
    narr = last(g, "narr")
    assert g.transcript[-1]["kind"] == "narr" and len(narr["text"].split()) == 3
    real, stack.provider.complete = stack.provider.complete, lambda m, ms: 1 / 0
    assert c.post("/api/model_error", json={"event": narr["event"], "explanation": "ні"}).status_code == 502
    stack.provider.complete = real
    assert last(g, "narr")["text"] == narr["text"]
    assert last(open_game(root=g.root), "narr")["text"] == narr["text"]


def test_the_server_stops_while_a_page_is_open(tmp_path):
    """An open page holds the event stream, which never ends by itself: a stop or restart of the
    app waited for it for ever."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    p = subprocess.Popen(
        [sys.executable, "-m", "app", "--port", str(port), "--campaign", "inn", "--canon", "none",
         "--campaigns", str(tmp_path)], cwd=ROOT, stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL)
    try:
        c = httpx.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=30)
        for _ in range(600):
            try:
                c.get("/api/state")
                break
            except httpx.TransportError:
                time.sleep(0.05)
        with c.stream("GET", "/api/events") as r:
            assert r.status_code == 200
            lines = r.iter_lines()  # kept: a dropped iterator closes the stream
            next(lines)
            p.terminate()
            p.wait(15)
    finally:
        p.kill()
        p.wait()
