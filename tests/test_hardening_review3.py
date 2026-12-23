"""Bugs found by the third independent review (reports/hardening/review3.md). Fakes only."""
from dataclasses import replace

import pytest

from harness.judge import FakeJudge
from harness.models import ACTION, PLAYER, CharacterProfile, Scene
from harness.pipeline import Engine, ModelConfig
from harness.npcgen import NORTHERN
from harness.policy import BudgetExceeded
from harness.providers import FakeProvider
from harness.scene_cast import SceneCast
from harness.state import StateChange
from harness.world.canon_adapter import ListCanon, ScheduledEvent
from harness.world.places import vizima
from harness.world.world import World
from conftest import change, diff, make_engine, narr
from test_hardening_unseen import PROFILES, Models, engine
from test_hardening_world_failure import CAST, T0, campaign, rules_for, snapshot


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


# -- a name the player types without its capital, in an action others only see ---------------------
def test_an_onlooker_does_not_read_a_known_name_typed_in_lower_case():
    people = [*PROFILES, CharacterProfile("marko", "Марко", "Писар.", appearance="худий писар")]
    eng = Engine(Models(False), people, Scene("Корчма", (PLAYER, "horst", "marko"), time=0),
                 models=ModelConfig(), judge=FakeJudge(), narration="prose", record_language=None)
    eng.names.learn(PLAYER, "marko", how="told", scene=eng.scene)

    def seen_by_horst(text):
        ev = eng._event(ACTION, [PLAYER], {"text": text, "actor": PLAYER})
        return eng.ctx._seen(ev, "horst")

    assert "марка" not in seen_by_horst("показую на марка пальцем")
    assert "худий писар" in seen_by_horst("показую на марка пальцем")
    eng.names.learn("horst", "marko", how="told", scene=eng.scene)
    assert "марка" in seen_by_horst("показую на марка пальцем")


def test_an_ordinary_word_in_the_players_action_is_left_alone():
    """He has never heard of Марко: «марку» is the coin."""
    people = [*PROFILES, CharacterProfile("marko", "Марко", "Писар.", appearance="худий писар")]
    eng = Engine(Models(False), people, Scene("Корчма", (PLAYER, "horst"), time=0),
                 models=ModelConfig(), judge=FakeJudge(), narration="prose", record_language=None)
    ev = eng._event(ACTION, [PLAYER], {"text": "кладу марку на стіл", "actor": PLAYER})
    assert "кладу марку на стіл" in eng.ctx._seen(ev, "horst")


# -- a bag given away in the player's words and taken in a line that is then cut -------------------
@pytest.mark.parametrize("how", ["cut", "model error"])
def test_a_full_bag_taken_in_a_line_written_again_is_still_full(how):
    taken = change("innkeeper", "inventory", "add", "bag", "innkeeper")
    eng, _ = make_engine({
        "narrator": [narr("N.")], "npc": ["I take the bag from you now.", "Give me the bag."],
        "extractor": [diff(changes=(change(PLAYER, "inventory", "remove", "bag", PLAYER), taken)),
                      diff(changes=(taken,))]})
    for item, where in (("bag", "worn"), ("letter", "in:item:bag")):
        eng.apply_state_change(StateChange(PLAYER, "inventory", "add", item, True,
                                           id=f"item:{item}", location=where))
    line = eng.turn("Here is the bag.", speakers=["innkeeper"]).utterances[0]
    if how == "cut":
        eng.interrupt_retroactive(4)
    else:
        eng.model_error(line.id, "too long")
    assert {
        c: {e.item: e.location for e in v.values()} for c, v in eng.live.snapshot().items() if v
    } == {"innkeeper": {"bag": None, "letter": "in:item:bag"}}


# -- a place that came onto the map with a canon event ---------------------------------------------
def test_a_place_a_canon_event_added_is_still_there_after_a_reopen(tmp_path):
    canon = ListCanon([ScheduledEvent("fire", T0 + 6, "старий млин", (), "The mill burns.", (), 0.9)])
    eng, w = campaign(tmp_path, rules_for("wait"),
                      {"narrator": [narr("N.")], "extractor": [diff()]})
    w.canon = canon
    w.play("Чекаю.", speakers=[])
    before = sorted(w.map.places)
    assert "старий млин" in before
    eng.close()
    again = Engine.open_campaign("c", FakeProvider(), root=tmp_path, models=ModelConfig(),
                                 judge=FakeJudge())
    assert sorted(World(again, vizima(), cast=CAST, canon=canon).map.places) == before
