"""A client that comes back with an old stream cursor (server restarted, or turns it missed
were dropped) is told to start over instead of staying silent or showing a gap (hardening)."""
from __future__ import annotations

import tempfile
import time

from starlette.testclient import TestClient

from app.server import create_app
from app.tests.test_app import _no_local_character_file, make, sse  # noqa: F401 - autouse fixture


def turn(g, text):
    g.start_turn(text)
    g.wait_idle()


def test_a_cursor_from_before_a_restart_gets_a_reset():
    root = tempfile.mkdtemp(prefix="harness-restart-")
    g = make(root=root)
    turn(g, "Привіт.")
    cursor = sse(TestClient(create_app(g)))[-1]["seq"]  # what the open page has seen
    time.sleep(1)  # a real restart takes longer than this
    again = make(root=root)  # the app was restarted
    got = again.events_after(cursor)
    assert [e["type"] for e in got] == ["reset"] and got[0]["seq"] > cursor
    turn(again, "Ще раз.")
    assert any(e["type"] == "turn_start" for e in again.events_after(cursor))
    assert again.events_after(cursor)[0]["type"] == "reset"


def test_a_cursor_older_than_the_kept_events_gets_a_reset_first():
    g = make()
    cursor = g.state()["resume_after"]
    turn(g, "Один.")
    assert g.events_after(cursor)[0]["type"] == "turn_start"  # nothing was dropped yet
    turn(g, "Два.")
    turn(g, "Три.")  # the first turn's events are gone now
    got = g.events_after(cursor)
    assert got[0]["type"] == "reset" and cursor < got[0]["seq"] < got[1]["seq"]


def test_an_up_to_date_cursor_and_zero_get_no_reset():
    g = make()
    for text in ("Один.", "Два.", "Три."):
        cursor = g.state()["resume_after"]
        turn(g, text)
        assert "reset" not in [e["type"] for e in g.events_after(cursor)]
    assert "reset" not in [e["type"] for e in g.events_after(0)]
