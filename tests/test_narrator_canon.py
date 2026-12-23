"""The narrator's «Relevant canon» is filtered by the player character's perception."""
from conftest import make_engine

from harness.models import PLAYER


def test_the_narrator_does_not_get_canon_that_only_others_know():
    eng, _ = make_engine({})
    eng.facts.add_canon("The mill widow buried silver under the mill.",
                        knowers=[("innkeeper", "told")])
    eng.facts.add_canon("The mill stands by the dam.")  # world lore: nobody's secret
    eng.facts.add_canon("The mill wheel is broken.", knowers=[(PLAYER, "told")])
    prompt = "\n".join(m["content"] for m in eng.ctx.narrator(eng.scene, "I look at the mill."))
    assert "stands by the dam" in prompt and "wheel is broken" in prompt
    assert "silver" not in prompt


def test_others_secrets_do_not_crowd_out_what_the_player_knows():
    eng, _ = make_engine({})
    for i in range(6):
        eng.facts.add_canon(f"Secret {i} about the old mill dam wheel.",
                            knowers=[("innkeeper", "told")])
    eng.facts.add_canon("The mill wheel is broken.", knowers=[(PLAYER, "told")])
    prompt = "\n".join(m["content"]
                       for m in eng.ctx.narrator(eng.scene, "The old mill dam wheel."))
    assert "wheel is broken" in prompt
