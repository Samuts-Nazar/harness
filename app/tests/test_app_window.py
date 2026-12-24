"""The window app's own part (app/window.py): the start screen, the key, two kinds of campaigns."""
import pytest
from starlette.testclient import TestClient

from app import window

GOOD = "sk-or-v1-" + "a" * 20
H = {"X-Harness": "1"}


@pytest.fixture
def shell(tmp_path, monkeypatch):
    monkeypatch.delenv(window.KEY, raising=False)
    monkeypatch.setenv(window.KEY, "")  # restored after the test even when the shell sets it
    return window.Shell(tmp_path, check=lambda k: None if k == GOOD else "OpenRouter не прийняв цей ключ.")


def start(c, **kw):
    return c.post("/app/start", json={"mode": "demo", "budget": 1, **kw}, headers=H)


def test_trial_game_opens_in_its_own_folder(shell, tmp_path):
    with TestClient(shell) as c:
        assert "Як граємо?" in c.get("/").text
        assert c.get("/app/status").json() .items() >= {"key": False, "budget": 1.0, "live": False, "demo": False}.items()
        assert start(c, budget=0.5).status_code == 200
        assert "Як граємо?" not in c.get("/").text and c.get("/api/state").status_code == 200
        assert start(c).status_code == 200  # a second click changes nothing
        assert c.get("/app/status").json() .items() >= {"key": False, "budget": 0.5, "live": False, "demo": True}.items()
    assert (tmp_path / "campaigns/demo/current.txt").exists()
    assert not (tmp_path / "campaigns/current.txt").exists()


def test_only_the_window_may_start_or_raise(shell):
    with TestClient(shell) as c:
        assert c.post("/app/start", json={"mode": "demo", "budget": 1}).status_code == 403
        assert c.post("/app/show").status_code == 403
        assert start(c, budget=500).status_code == 400
        assert start(c, mode="other").status_code == 400
    assert shell.game is None


def test_key_is_checked_then_saved_and_never_shown(shell, tmp_path, capsys):
    asked = []

    class Game:
        def close(self):
            pass

    def build(a):
        asked.append(a)
        return Game()
    shell.build = build
    (tmp_path / ".env").write_text("OTHER=1\n", encoding="utf-8")
    with TestClient(shell) as c:
        for bad in ("", "x y", "sk-or-v1-wrong-wrong"):
            r = start(c, mode="live", key=bad)
            assert r.status_code == 400 and r.json()["key"] and (not bad or bad not in r.text)
        assert not asked and "OPENROUTER" not in (tmp_path / ".env").read_text(encoding="utf-8")
        r = start(c, mode="live", key=GOOD, budget=0.25)
        assert r.status_code == 200 and GOOD not in r.text
    assert asked[0].live and asked[0].budget == 0.25 and asked[0].campaigns == str(tmp_path / "campaigns")
    assert asked[0].writer == window.WRITERS[0][0]
    saved = (tmp_path / ".env").read_text(encoding="utf-8")
    assert "OTHER=1" in saved and GOOD in saved
    assert GOOD not in "".join(capsys.readouterr())
    assert window.Shell(tmp_path).key() == GOOD


def test_a_failed_start_is_told_and_can_be_repeated(shell):
    def broken(a):
        raise RuntimeError("no")
    shell.build, good = broken, shell.build
    with TestClient(shell) as c:
        assert "RuntimeError" in start(c).json()["error"]
        shell.build = good
        assert start(c).status_code == 200


def test_every_writer_is_within_the_price_policy():
    for name, _ in window.WRITERS:
        assert "/" in name and "mimo" not in name and "claude" not in name


@pytest.fixture
def server():
    """A local model server as PolyStrata answers: a router that lists an unloaded model first."""
    import json
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer
    seen = []

    class H(BaseHTTPRequestHandler):
        def send(self, body):
            raw = json.dumps(body).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            self.send({"data": [{"id": "qwen4-35b-a3b", "status": {"value": "unloaded"}},
                                {"id": "gemma-4-26b-a4b", "status": {"value": "loaded"}}]})

        def do_POST(self):
            seen.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self.send({"choices": [{"message": {"content": "Так."}}]})

        def log_message(self, *a):
            pass
    s = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_port}", seen
    s.shutdown()
    s.server_close()


def test_a_local_model_is_found_and_plays_without_a_key(shell, server, tmp_path):
    base, seen = server
    with TestClient(shell) as c:
        for bad in ("polystrata", "http://127.0.0.1:1"):
            r = start(c, mode="local", local=bad)
            assert r.status_code == 400 and not r.json()["key"]
        assert start(c, mode="local", local=base + "/v1").status_code == 200
        assert c.get("/app/status").json()["local"] == base + "/v1"
        st = shell.game.stack if hasattr(shell.game, "stack") else None
        assert st is None or st.models.narrator == "gemma-4-26b-a4b"
    from harness.providers import LocalProvider
    url, model = window.find_local(base)
    assert model == "gemma-4-26b-a4b"
    assert LocalProvider(url).complete(model, [{"role": "user", "content": "?"}]) == "Так."
    assert seen[-1]["chat_template_kwargs"] == {"enable_thinking": False}
