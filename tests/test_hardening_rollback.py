"""Rollback guards: what a failed or replaced turn, line or passage must take with it (and what a
replacement must carry over). Fake providers and judges only."""
import pytest

import test_readable as tr
import test_scene_cast as sc
from harness.judge import FakeJudge
from harness.models import PLAYER, PORTRAIT_LEAK, UTTERANCE, Scene
from harness.outcome import OUTCOME
from harness.pipeline import Engine, ExtractionRejected, ModelConfig
from harness.providers import FakeProvider, ProviderError
from conftest import diff, make_engine, narr
from test_names import make, narr_prompts
from test_switches import yen_engine


@pytest.fixture(autouse=True)
def _data_in_tmp(tmp_path, monkeypatch):
    monkeypatch.setattr(tr.readable, "DATA_DIR", tmp_path)


def test_a_turn_that_fails_after_reading_does_not_move_the_clock(tmp_path):
    tr.book(tmp_path)
    eng, _ = tr.engine(tmp_path, {"narrator": [ProviderError("down")],
                                  "reader": [tr.TERMS, tr.READER_OK]},
                       {"read_intent": True, "read_duration": "hours"})
    tr.give(eng, content={"file": "book.txt"})
    t0 = eng.scene.time
    with pytest.raises(ProviderError):
        eng.turn("*читаю нотатник про джинів*", speakers=["innkeeper"])
    assert eng.scene.time == t0
    assert tr.read_facts(eng) == [], "nothing was read, so nothing is remembered"


def test_work_queued_for_a_failed_turn_does_not_run_on_the_next():
    """The world queues its catch-up for after the turn's bookkeeping; a turn that is undone must
    not leave it to run later."""
    eng, _ = make_engine({"narrator": [narr("N.")] * 2, "extractor": ["no", "no", diff()]})
    ran = []
    eng.after_settle.append(lambda: ran.append(1))
    with pytest.raises(ExtractionRejected):
        eng.turn("hello", speakers=[])
    eng.turn("hello again", speakers=[])
    assert ran == []


def test_a_name_the_player_wrote_in_a_failed_turn_is_not_learned():
    eng, _ = make({"narrator": [ProviderError("down")]})
    with pytest.raises(ProviderError):
        eng.turn("Горсте, налий.", speakers=["horst"])
    assert not eng.names.knows(PLAYER, "horst")


def test_a_rewritten_passage_is_not_told_about_an_earlier_turns_reading(tmp_path):
    tr.book(tmp_path)
    eng, prov = tr.engine(tmp_path, {"narrator": ["N."] * 3, "reader": [tr.TERMS, tr.READER_OK],
                                     "extractor": [diff()] * 6},
                          {"read_intent": [True, False]})
    tr.give(eng, content={"file": "book.txt"})
    eng.turn("*читаю нотатник про джинів*", speakers=[])
    eng.turn("*сиджу*", speakers=[])
    eng.model_error(eng.last_world_output().id, "too short")
    again = [m for model, m in prov.calls if model == "narrator"][-1][-1]["content"]
    assert "What the player character read" not in again


def test_a_rewritten_passage_is_not_told_how_an_earlier_attempt_ended():
    eng, prov = make_engine(
        {"narrator": ["N."] * 3, "extractor": [diff()] * 6},
        outcomes=True, judge=FakeJudge({"outcome_attempt": [True, False],
                                        "outcome_verdict": "fails",
                                        "outcome_reason": "lacks_means"}))
    eng.turn("*ламаю двері*", speakers=[])
    assert eng.log.active([OUTCOME])
    eng.turn("*сиджу*", speakers=[])
    before = len(prov.calls)
    eng.model_error(eng.last_world_output().id, "too short")
    first = [m for model, m in prov.calls if model == "narrator"][0][-1]["content"]
    again = [m for model, m in prov.calls[before:] if model == "narrator"][-1][-1]["content"]
    outcome_note = next(x for x in first.splitlines() if "fail" in x.lower())
    assert outcome_note not in again


# -- a hidden-layer leak stays used when its line is replaced ----------------------------------------
def _leaks(e):
    return e.log.active([PORTRAIT_LEAK])


def _leaked_line(npc_lines, judge_rules=None):
    e = yen_engine(judge_rules, npc=npc_lines)
    e.ctx.relations.set("yen", PLAYER, "client", 0.1, 0.4, "test", e.scene, None)
    e.turn("Добрий день.", speakers=["yen"])
    assert len(_leaks(e)) == 1
    return e, e.log.last_npc_utterance()


@pytest.mark.parametrize("replace_it", [
    lambda e, line: e.interrupt_retroactive(2).id,
    lambda e, line: e.model_error(line.id, "wrong").new_event,
], ids=["cut", "model_error"])
def test_a_replaced_line_keeps_the_scenes_leak_used(replace_it):
    e, line = _leaked_line(("— Що тобі треба зараз?", "— Кажи коротше."))
    new = replace_it(e, line)
    assert [x.cause_id for x in _leaks(e)] == [new]


def test_a_rewritten_gesture_uses_up_the_leak_its_prompt_carried():
    e = yen_engine(npc=("Вона торкається зірки на шиї.",))
    ev = e._event("action", ["yen"], {"text": "Йеннефер киває.", "by": "yen", "gesture": True})
    e.ctx.relations.set("yen", PLAYER, "client", 0.1, 0.4, "test", e.scene, None)
    res = e.model_error(ev.id, "she did not nod")
    assert res.regenerated
    assert [x.cause_id for x in _leaks(e)] == [res.new_event]
    assert "A star pendant gesture." not in e.ctx.character_view("yen", e.scene).messages()[-1]["content"]


# -- a dropped draft leaves nothing in the saved campaign ----------------------------------------------
def test_a_passer_by_of_a_failed_turn_is_not_in_the_reopened_campaign(tmp_path):
    lister = ["худий хлопчик-посильний"]
    prov = FakeProvider(script={"narrator": ["Увійшов худий хлопчик-посильний."],
                                "extractor": [*lister, "none", "broken", "broken"]})
    judge = FakeJudge({"director_narration": True, "director_next": "nobody"})
    eng = Engine.create_campaign("c", prov, sc.PROFILES, Scene("корчма", (PLAYER, "horst"), 0),
                                 root=tmp_path, models=ModelConfig(), judge=judge,
                                 record_language=None)
    eng.scene_cast = sc.SceneCast(sc.Calendar(sc.HERE), culture="northern")
    before = set(eng.profiles)
    with pytest.raises(ExtractionRejected):
        eng.turn("*Озираюсь.*")
    eng.close()
    again = Engine.open_campaign("c", prov, root=tmp_path, models=ModelConfig(), judge=judge)
    assert set(again.profiles) == before and again.scene.present == (PLAYER, "horst")
