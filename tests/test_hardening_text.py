"""Hardening of npcgen, glossary, assistant and the text checks against odd model replies."""
import pytest

from harness import npcgen
from harness.assistant import parse


@pytest.mark.parametrize("reply", ["born: 2020-13-45", "a: " + "[" * 4000, "stances: !!python/name:os.system",
                                   "```yaml\nstances: [1]\nswitches: 5\n```", "", None, "- a\n- b"])
def test_an_unusable_portrait_reply_is_none_not_a_crash(reply):
    why = []
    spec = npcgen.generate_npc("seed", 1, culture=npcgen.NORTHERN)
    assert npcgen.short_portrait(spec, None, lambda m: reply, on_fail=why.append) is None
    assert why


def test_quotes_are_taken_off_a_suggestion_only_when_they_wrap_it():
    assert parse('«Добрий вечір»\n"Сідаю"\nКажу: «Добрий вечір»\n«Ні», — відказую', 4) == [
        "Добрий вечір", "Сідаю", "Кажу: «Добрий вечір»", "«Ні», — відказую"]
