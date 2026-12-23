"""Hardening of the turn loop: rollback completeness, cut-ins, corrections. Fakes only."""
import pytest

from harness.models import INTERRUPTION, PLAYER, UTTERANCE
from harness.streaming import InterruptHandle
from conftest import diff, fact, make_engine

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
