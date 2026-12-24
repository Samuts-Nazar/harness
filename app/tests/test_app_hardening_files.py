"""Damaged side files of a campaign never stop it from opening (hardening)."""
from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from app.tests.test_app import _no_local_character_file, make  # noqa: F401 - autouse fixture


def saved() -> tuple[str, Path]:
    root = tempfile.mkdtemp(prefix="harness-files-")
    g = make(root=root)
    g.start_turn("Привіт.")
    g.wait_idle()
    return root, g.eng.campaign_dir


@pytest.mark.parametrize("name,data", [
    ("inks.json", b"[1, 2]"), ("inks.json", b"null"), ("inks.json", b'{"a'), ("inks.json", b"\xff"),
    ("translations.json", b"[]"), ("translations.json", b"null"), ("translations.json", b'"x"'),
    ("ratings.jsonl", b'{"event": 3}\n\xff\n{"event": 4, "rating": "up"}\n'),
    ("token_salt.txt", b"\xff\xfe"), ("shown_narration.json", b"{\"1\": 5}"),
])
def test_a_damaged_side_file_is_ignored(name, data):
    root, folder = saved()
    (folder / name).write_bytes(data)
    g = make(root=root)
    assert g.state()["transcript"] and g.panel()["name"]
    assert g.ratings() in ({}, {"4": "up"})
    g.start_turn("Ще раз.")
    g.wait_idle()
    assert g.transcript[-1]["kind"] != "intro" and g.phase == "idle"


def test_the_ratings_report_skips_a_damaged_line(tmp_path, capsys):
    from app import ratings_report

    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "ratings.jsonl").write_bytes(
        b'\xff\n{"model": "m1", "role": "npc", "rating": "up"}\n')
    ratings_report.main([str(tmp_path)])
    assert "m1" in capsys.readouterr().out


def test_a_failed_write_of_the_current_pointer_keeps_the_saved_game_current(monkeypatch):
    """A full disk (or a crash) half way through must not leave an empty pointer, which would
    silently start a new game at the next launch."""
    root, folder = saved()
    real = Path.write_text

    def full_disk(path, *a, **k):
        if not path.name.startswith("current"):
            return real(path, *a, **k)
        open(path, "w", encoding="utf-8").close()  # the file is already truncated when the write fails
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(Path, "write_text", full_disk)
    with pytest.raises(OSError):
        make(root=root)
    monkeypatch.undo()
    assert make(root=root).eng.campaign_dir == folder
