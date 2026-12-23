"""A judge that is down must not break a turn, and must fail to the safe side."""
import pytest

import test_readable as tr
from harness.judge import FakeJudge, JudgeError, default_fake_judge
from harness.models import PLAYER
from harness.outcome import OUTCOME
from harness.providers import ProviderError
from harness.state import StateChange
from conftest import diff, fact, make_engine, narr
from test_names import make
from test_switches import yen_engine


class Down(FakeJudge):
    """Every judgment with one of `tags` fails; the others answer as the offline default."""

    def __init__(self, *tags, rules=None):
        super().__init__({**default_fake_judge().rules, **(rules or {})})
        self.tags = set(tags)

    def ask(self, state, questions):
        if any(q.tag in self.tags for q in questions.values()):
            raise JudgeError("down")
        return super().ask(state, questions)


@pytest.fixture(autouse=True)
def _data_in_tmp(tmp_path, monkeypatch):
    monkeypatch.setattr(tr.readable, "DATA_DIR", tmp_path)


def test_quoted_speech_in_the_narration_is_still_refused():
    eng, _ = make_engine({"narrator": [narr('The bard says "run".'), narr("The bard looks up.")],
                          "extractor": [diff()]}, judge=Down("narrator_speech"))
    assert eng.turn("I wait", speakers=[]).narration == "The bard looks up."


def test_nothing_is_flagged_as_noticed_without_a_verdict():
    eng, prov = make_engine({"npc": ["Hm."], "narrator": [narr("N.")], "extractor": [diff()]},
                            judge=Down("salience"))
    eng.apply_state_change(StateChange(PLAYER, "equipment", "add", "a drawn knife"))
    eng.turn("I wait", speakers=["bard"])
    prompt = [m for model, m in prov.calls if model == "npc"][0][-1]["content"]
    assert "You have just noticed" not in prompt and "a drawn knife" in prompt


def test_a_loud_fact_is_recorded_without_an_attitude():
    eng, _ = make_engine({"narrator": [narr("N.")],
                          "extractor": [diff(fact("The mill burns", "player", 0.9))]},
                         judge=Down("attitude_direction"))
    eng.turn("The mill burns!", speakers=[])
    assert [f.content for f in eng.facts.all_campaign(eng.scene.time)] == ["The mill burns"]


def test_a_name_said_aloud_is_learned_when_nobody_can_say_whom_it_names():
    eng, _ = make({"narrator": [narr("N.")], "npc": ["Ельзо, налий."], "extractor": [diff()]},
                  judge=Down("name_binds"))
    eng.turn("Добрий вечір.", speakers=["horst"])
    assert eng.names.knows(PLAYER, "elza")


def test_a_turn_goes_on_without_reading(tmp_path):
    tr.book(tmp_path)
    eng, prov = tr.engine(tmp_path, {"narrator": ["N."], "extractor": [diff()]})
    eng.judge.inner = Down("read_intent")
    tr.give(eng, content={"file": "book.txt"})
    assert eng.turn("*читаю нотатник*", speakers=[]).narration == "N."
    assert tr.read_facts(eng) == []


def test_the_relationship_stays_as_it_was():
    e = yen_engine(npc=("— Кажи.",))
    e.judge.inner = Down("portrait_switch")
    before = e.ctx.relations.get("yen", PLAYER)
    e.turn("Я приніс тобі води.", speakers=["yen"])
    after = e.ctx.relations.get("yen", PLAYER)
    assert (after.rung, after.warmth, after.trust) == (before.rung, before.warmth, before.trust)
    assert e.log.last_npc_utterance().payload["text"] == "— Кажи."


def test_the_turn_goes_on_when_the_players_attempt_cannot_be_judged():
    eng, _ = make_engine({"narrator": [narr("N.")], "extractor": [diff()]}, outcomes=True,
                         judge=Down("outcome_attempt", rules={"character_death": True}))
    assert eng.turn("I jump", speakers=[]).narration == "N."
    assert not eng.ended and eng.log.active([OUTCOME]) == []


def test_an_attack_that_cannot_be_judged_kills_nobody():
    eng, _ = make_engine({"narrator": [narr("N.", actions=["Spy stabs Geralt"])],
                          "extractor": [diff()]},
                         outcomes=True,
                         judge=Down("outcome_verdict", rules={"outcome_attempt": False,
                                                              "npc_act_against_player": True,
                                                              "character_death": True}))
    eng.turn("I wait", speakers=[])
    assert not eng.ended and eng.log.active([OUTCOME]) == []


def test_the_narration_is_not_skipped_when_the_director_is_down():
    eng, prov = make_engine({"narrator": ["The room is quiet."],
                             "npc": ["Hm."], "extractor": ["none", diff(), diff()]},
                            narration="prose", judge=Down("director_narration"))
    eng.log.append("narration", game_time=0, location="Inn", payload={"text": "earlier"})
    res = eng.turn("Hello.")
    assert res.narration == "The room is quiet."


def test_a_turn_stands_when_the_actions_of_the_narration_cannot_be_listed():
    eng, _ = make_engine({"narrator": ["The bard stands up."],
                          "extractor": [ProviderError("down"), diff()]}, narration="prose")
    assert eng.turn("I wait", speakers=[]).narration == "The bard stands up."


def test_a_turn_stands_when_the_resolution_of_an_attack_cannot_be_narrated():
    eng, _ = make_engine({"narrator": [narr("N.", actions=["Spy stabs Geralt"]),
                                       ProviderError("down")],
                          "extractor": [diff()]},
                         outcomes=True,
                         judge=Down(rules={"outcome_attempt": False, "outcome_verdict": "fails",
                                           "npc_act_against_player": True}))
    res = eng.turn("I wait", speakers=[])
    assert res.narration == "N." and eng.log.active([OUTCOME])


def test_a_rewritten_line_is_kept_when_it_cannot_be_checked():
    eng, _ = make_engine({"narrator": [narr("N.")], "npc": ["The king is dead.", "Good day."],
                          "extractor": [diff()] * 2},
                         judge=Down("challenge_still_has",
                                    rules={"knowledge_channel": "none"}))
    eng.facts.add_canon("The inn is old.", knowers=[("innkeeper", "told")])
    line = eng.turn("hello", speakers=["innkeeper"]).utterances[0]
    out = eng.challenge_line(line.id, "he cannot know that")
    assert out.regenerated and eng.log.last_npc_utterance().payload["text"] == "Good day."
