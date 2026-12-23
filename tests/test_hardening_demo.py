"""The offline demo runs to the end on its own script."""
from harness import demo


def test_offline_demo_plays_every_turn(tmp_path, capsys):
    demo.main(["--campaign-dir", str(tmp_path / "demo")])
    out = capsys.readouterr().out
    assert out.count("\n> Geralt: ") == len(demo.TURNS)
    assert "dev view: judgments" in out
    assert "new_facts" not in out, "a scripted extractor reply was used as something else"
    assert "[interrupted; private intent:]" in out, "the bard is cut off in the last turn"
    assert "[action]    Dandelion tunes his lute" in out
