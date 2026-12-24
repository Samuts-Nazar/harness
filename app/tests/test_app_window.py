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
        assert c.get("/app/status").json() == {"key": False, "budget": 1.0, "live": False, "demo": False}
        assert start(c, budget=0.5).status_code == 200
        assert "Як граємо?" not in c.get("/").text and c.get("/api/state").status_code == 200
        assert start(c).status_code == 200  # a second click changes nothing
        assert c.get("/app/status").json() == {"key": False, "budget": 0.5, "live": False, "demo": True}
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
