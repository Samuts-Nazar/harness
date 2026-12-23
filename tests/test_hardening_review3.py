"""Bugs found by the third independent review (reports/hardening/review3.md). Fakes only."""
from dataclasses import replace

import pytest

from harness.judge import FakeJudge
from harness.models import ACTION, PLAYER, CharacterProfile, Scene
from harness.pipeline import Engine, ModelConfig
from harness.npcgen import NORTHERN
from harness.policy import BudgetExceeded
from harness.scene_cast import SceneCast
from harness.state import StateChange
from conftest import diff, narr
from test_hardening_unseen import PROFILES, Models, engine
from test_hardening_world_failure import campaign, rules_for, snapshot


def _spent(*_a):
    raise BudgetExceeded("spent $0.50 >= cap $0.50")


# -- the budget ends in the middle of a turn: nothing of the turn stays ----------------------------
@pytest.mark.parametrize("parallel", [False, True], ids=["sequential", "parallel"])
def test_a_newcomer_does_not_stay_when_the_money_ends_as_they_walk_in(parallel):
    eng, _, judge = engine(parallel)
    eng.scene_cast = SceneCast(culture=NORTHERN)
    eng.apply_state_change(StateChange("horst", "equipment", "add", "a bloody apron", True))
    judge.rules.update(salience=_spent, cast_plausible=True)
    before = [e.id for e in eng.log.active()], eng.scene.present, set(eng.profiles)
    with pytest.raises(BudgetExceeded):
        eng.turn("Озираюся.")
    assert ([e.id for e in eng.log.active()], eng.scene.present, set(eng.profiles)) == before


def test_nobody_becomes_an_agent_by_a_turn_that_failed_in_the_worlds_catch_up(tmp_path):
    eng, w = campaign(tmp_path, rules_for("nothing"),
                      {"narrator": [narr("N.")], "npc": ["Aye."], "extractor": [diff()]})
    before = snapshot(eng, w)
    w.register_news = _spent
    with pytest.raises(BudgetExceeded):
        w.play("Добрий вечір.", speakers=["innkeeper"])
    assert snapshot(eng, w) == before
    assert eng.agents.agents() == []


def test_a_death_of_old_age_in_a_turn_that_failed_did_not_happen(tmp_path):
    eng, w = campaign(tmp_path, rules_for("nothing"),
                      {"narrator": [narr("N.")], "npc": ["Aye."], "extractor": [diff()]})
    man = eng.fresh_npc("old", NORTHERN)
    eng.add_npc(man, description="Дід.", appearance="сивий дід")
    old = eng.vitals.people[man.id]
    eng.vitals.people[man.id] = replace(old, death_t=eng.scene.time + 1)
    eng.enter_scene(man.id)
    before = snapshot(eng, w)
    w.register_news = _spent
    with pytest.raises(BudgetExceeded):
        w.play("Добрий вечір.", speakers=["innkeeper"])
    assert snapshot(eng, w) == before and man.id not in eng.dead()
