"""Hardening: state, knowledge and the world (epistemic isolation, rollback, parsing)."""
import json

import pytest

from conftest import make_engine
from harness.models import PLAYER
from harness.state import StateChange


def text_of(messages):
    return "\n".join(m["content"] for m in messages)


def test_narrator_does_not_see_what_others_hide():
    eng, _ = make_engine({})
    eng.apply_state_change(StateChange("bard", "inventory", "add", "poisoned dagger", observable=False))
    eng.apply_state_change(StateChange("bard", "clothing", "add", "red doublet"))
    eng.apply_state_change(StateChange("bard", "internal", "add", "sleeping curse",
                                       channel="magic", aware=False))
    eng.apply_state_change(StateChange(PLAYER, "inventory", "add", "lucky coin", observable=False))
    prompt = text_of(eng.ctx.narrator(eng.scene, "I look around."))
    assert "red doublet" in prompt and "lucky coin" in prompt  # seen, and his own
    assert "poisoned dagger" not in prompt
    assert "sleeping curse" not in prompt


# -- judge parsing ---------------------------------------------------------------------------------
from harness.judge import (LLMJudge, choice_q,  # noqa: E402
                           score_q, yes_no_q)
from harness.providers import FakeProvider  # noqa: E402


def llm(*replies):
    return LLMJudge(FakeProvider(script={"j": list(replies)}), "j")


def one(judge, q):
    return judge.ask(["s"], {"q": q})["q"]


@pytest.mark.parametrize("answer", [True, "true", "Yes", "так"])
def test_llm_judge_reads_every_spelling_of_yes(answer):
    j = llm(*[json.dumps({"q": {"answer": answer}})] * 2)
    assert one(j, yes_no_q("?")).answer is True


@pytest.mark.parametrize("answer", ["maybe", "", None, 1.5])
def test_llm_judge_does_not_take_a_non_answer_as_no(answer):
    good = json.dumps({"q": {"answer": "yes"}})
    j = llm(json.dumps({"q": {"answer": answer}}), good)
    assert one(j, yes_no_q("?")).answer is True  # asked again


@pytest.mark.parametrize("p", [95, -3, float("nan")])
def test_llm_judge_keeps_probabilities_in_range(p):
    for answer in ("yes", "no"):
        got = one(llm(json.dumps({"q": {"answer": answer, "p_yes": p}})), yes_no_q("?"))
        assert 0.0 <= got.probability <= 1.0
        assert all(0.0 <= v <= 1.0 for v in got.probabilities.values())


def test_llm_judge_rejects_a_score_that_is_not_a_number():
    bad = json.dumps({"q": {"answer": float("nan")}})
    j = llm(bad, json.dumps({"q": {"answer": 2}}))
    assert one(j, score_q("?", legend=("a", "b", "c"))).answer == 2

