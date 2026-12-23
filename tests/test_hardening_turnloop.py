"""Hardening of the turn loop: rollback completeness, cut-ins, corrections. Fakes only."""
import pytest

from harness.judge import FakeJudge
from harness.models import INTERRUPTION, PLAYER, UTTERANCE
from harness.streaming import InterruptHandle
from conftest import change, diff, fact, make_engine

LINE = "I saw the stranger near the well and he carried a black sword"


def _script(lines=(LINE,), extractor=None, n=4):
    return {"narrator": ["N."] * n, "npc": list(lines),
            "extractor": list(extractor or [diff()] * n)}


def cut_after(eng, k, text="hello", **kw):
    h, count = InterruptHandle(), []

    def on_word(npc, w):
        count.append(w)
        if len(count) == k:
            h.request()

    return eng.turn(text, handle=h, on_word=on_word, speakers=["innkeeper"], **kw)


# -- a replaced cut line takes its interruption with it ----------------------------------------
def test_model_error_on_a_cut_line_drops_its_interruption_and_unsaid_intent():
    eng, _ = make_engine(_script(lines=(LINE, "Nothing to say.")))
    res = cut_after(eng, 4)
    eng.model_error(res.utterances[0].id, "he never saw anyone")
    assert eng.intents.pending("innkeeper") == [], "the unsaid rest of a removed line"
    assert eng.log.active([INTERRUPTION]) == []
    assert not [f for f in eng.facts.visible_to("bard", eng.scene.time) if "interrupted" in f.content]


# -- a correction settles the slow lane first --------------------------------------------------
def _drawn_sword():
    return diff(changes=(change("innkeeper", "equipment", "add", "a knife", "innkeeper"),))


@pytest.mark.parametrize("correct", [
    lambda eng, line: eng.model_error(line, "he has no knife"),
    lambda eng, line: eng.interrupt_retroactive(2),
    lambda eng, line: eng.challenge_line(line, "he could not know"),
], ids=["model_error", "cut", "challenge"])
def test_a_correction_before_settle_leaves_nothing_of_the_removed_line(correct):
    eng, _ = make_engine(_script(lines=("Look at my knife there", "Nothing."),
                                 extractor=[_drawn_sword(), diff(), diff()]),
                         judge=FakeJudge({"knowledge_channel": "none"}))
    eng.facts.add_canon("The inn is old.", knowers=[("innkeeper", "told")])
    res = eng.turn("hello", speakers=["innkeeper"], defer_slow=True)
    correct(eng, res.utterances[0].id)
    eng.settle()
    assert ("equipment", "a knife") not in eng.live.snapshot().get("innkeeper", {})
