"""The player's panel and people drawer show only what the player character knows."""
from __future__ import annotations

import pytest

from app import campaigns
from harness.models import PLAYER
from test_app_cast import make, play


@pytest.fixture(autouse=True)
def _no_local_character_file(monkeypatch, tmp_path):
    monkeypatch.setattr(campaigns, "DATA_FILE", tmp_path / "missing.md")


def _cast(g, cid="horst"):
    return [{"tok": g.camp.tok(cid), "label": "x", "ink": "#000000", "present": True}]


def test_the_panel_names_nobody_the_player_has_not_learned():
    g = make()
    play(g)
    assert not g.eng.names.knows(PLAYER, "horst")
    g.eng.facts.add_canon("Горст тримає корчму вже десять років.",
                          knowers=[(PLAYER, "told")])
    g.camp.translate = None  # a campaign whose records need no translation
    prose = g._compute_panel()["prose"]
    assert any("десять років" in p for p in prose)
    assert not any("Горст" in p for p in prose)


def test_the_people_drawer_holds_no_fact_only_others_know():
    g = make()
    play(g)
    look = g.eng.profiles["horst"].appearance
    g.eng.facts.add_canon(f"{look} ховає борги від сестри.", knowers=[("elza", "told")])
    known = g._compute_known(_cast(g))
    assert not any("борги" in f for facts in known.values() for f in facts)


def test_a_name_brought_back_by_the_translation_is_masked_in_the_drawer():
    g = make()
    play(g)
    look = g.eng.profiles["horst"].appearance
    g.camp.translate = lambda texts: [t.replace("Horst", "Горст") for t in texts]
    g.eng.facts.add_canon(f"{look}, called Horst, keeps the inn.", knowers=[(PLAYER, "told")])
    facts = g._compute_known(_cast(g))[g.camp.tok("horst")]
    assert any("keeps the inn" in f for f in facts)
    assert not any("Горст" in f for f in facts)
