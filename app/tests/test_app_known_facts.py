"""The people drawer: a fact belongs to a person when it names them, not when their name is a
piece of another word (deferred minor of the book UI: «fact-to-person substring matching»)."""
from __future__ import annotations

from app import campaigns
from app.game import Game
from app.stacks import fake_stack
from harness.models import PLAYER, CharacterProfile


def test_a_name_inside_another_name_brings_no_facts(monkeypatch, tmp_path):
    monkeypatch.setattr(campaigns, "DATA_FILE", tmp_path / "missing.md")
    g = Game(lambda new: campaigns.open_campaign(fake_stack(), root=tmp_path, new=new), pace=0.0,
             suggestions=False)
    for cid, name in (("anna", "Анна"), ("hanna", "Ганна")):
        g.eng.profiles[cid] = CharacterProfile(cid, name, "Жінка.")
    for text in ("Ганна owns the mill.", "Анну seen at the well."):
        g.eng.facts.add_canon(text, knowers=[(PLAYER, "told")])
    cast = [{"tok": g.camp.tok(c), "label": c, "ink": "#000000", "present": True}
            for c in ("anna", "hanna")]
    known = g._compute_known(cast)
    assert known[g.camp.tok("anna")] == ["Анну seen at the well."]
    assert known[g.camp.tok("hanna")] == ["Ганна owns the mill."]
