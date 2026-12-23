"""Page and server around «a new game» and the event stream (hardening)."""
from __future__ import annotations

import json
import tempfile

import pytest
from starlette.testclient import TestClient

from app.campaigns import open_campaign
from app.game import Game
from app.server import create_app
from app.stacks import fake_stack
from app.tests.test_app import _no_local_character_file  # noqa: F401 - autouse fixture
from app.tests.test_app_client import NODE, PANEL, run

node = pytest.mark.skipif(NODE is None, reason="node is not installed")


@node
def test_a_new_game_after_the_end_gives_the_composer_back():
    """The death was shown, then a new campaign began from another device (event `reset`)."""
    alive = {"title": "t", "live": False, "clock": "x", "panel": PANEL, "transcript": []}
    got = run({"events": [{"type": "ended", "chronicle": []}],
               "eval": f"(render({json.dumps(alive)}), $('composer').hidden)"})
    assert got["value"] is False


@node
def test_a_dropped_connection_is_not_a_script_error():
    """The browser's own `error` event of the EventSource has no data."""
    expr = ("(() => { const l = {}; EventSource = function () { this.close = () => {};"
            " this.addEventListener = (t, f) => { l[t] = f; }; }; connect(0); l.error({});"
            " return 'ok'; })()")
    assert run({"events": [], "eval": expr})["value"] == "ok"


@node
def test_a_refused_new_game_says_why():
    expr = ("(async () => { confirm = () => true; fetch = async () => ({ ok: false,"
            " json: async () => ({ error: 'Хід триває.' }) });"
            " await $('btnNew').click(); return $('errbar').textContent; })()")
    assert run({"events": [], "eval": expr})["value"] == "Хід триває."


def test_a_campaign_that_cannot_be_made_is_a_message_and_the_old_one_stays():
    stack, root = fake_stack(), tempfile.mkdtemp(prefix="harness-new-")

    def opener(new):
        if new:
            raise OSError("disk full")
        return open_campaign(stack, root=root)

    g = Game(opener, pace=0)
    r = TestClient(create_app(g), raise_server_exceptions=False).post("/api/campaign/new")
    assert r.status_code == 502 and r.json()["error"]
    g.start_turn("Привіт.")
    g.wait_idle()
    assert g.transcript[-1]["kind"] != "intro"


@node
def test_a_new_game_refused_on_the_final_screen_says_why_there():
    """The final screen covers the error bar: the reason is written on the screen itself."""
    expr = ("(async () => { fetch = async () => ({ ok: false,"
            " json: async () => ({ error: 'Хід триває.' }) }); showFinale([]);"
            " await $('btnNewFinale').click();"
            " return $('finaleBody').children.map((c) => c.textContent).join(); })()")
    assert "Хід триває." in run({"events": [], "eval": expr})["value"]
