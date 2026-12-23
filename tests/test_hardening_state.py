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
