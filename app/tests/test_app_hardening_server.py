"""Malformed requests to the server are 4xx with a message, never a 500 (hardening)."""
from __future__ import annotations

import pytest
from starlette.testclient import TestClient

from app.server import create_app
from app.tests.test_app import _no_local_character_file, make  # noqa: F401 - autouse fixture

POSTS = ("/api/turn", "/api/presence", "/api/challenge", "/api/model_error", "/api/cut",
         "/api/rate", "/api/ink", "/api/package/check", "/api/package/start")
BODIES = (b"", b"{", b"\xff\xfe", b"[1]", b"5", b"null", b'"x"', b"[" * 100_000,
          b'{"event": 1e999, "after_words": 1, "kind": "npc", "rating": "up"}')


@pytest.fixture(scope="module")
def client():
    g = make()
    with TestClient(create_app(g), raise_server_exceptions=False) as c:
        c.game = g
        yield c


@pytest.mark.parametrize("path", POSTS)
def test_a_bad_body_is_never_a_500(client, path):
    for body in BODIES:
        r = client.post(path, content=body)
        assert r.status_code < 500, (path, body[:40], r.status_code)
    client.game.wait_idle()


@pytest.mark.parametrize("body", [{"text": None}, {"text": 5}, {"text": ["a"]}, {}])
def test_a_turn_needs_a_text_string(client, body):
    before = client.game.turn_no
    assert client.post("/api/turn", json=body).status_code == 400
    client.game.wait_idle()
    assert client.game.turn_no == before


def test_a_bad_stream_cursor_is_not_a_500(client):
    assert client.get("/api/events?after=abc&until_idle=1").status_code == 200
    r = client.get("/api/events?until_idle=1", headers={"Last-Event-ID": "x"})
    assert r.status_code == 200
