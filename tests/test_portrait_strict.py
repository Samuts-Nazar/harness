"""Hand-written portraits: a mistake is reported as PortraitError with the field, never a crash of
another kind or a stance that silently can never be selected (deferred minor of portraits, task 1)."""
from __future__ import annotations

import pytest

from harness.portrait import PortraitError, parse_portrait

GOOD = {"id": "p", "character": "c", "name": "Н", "phase": "x", "core": "c", "hidden": "h",
        "leaks": [], "voice": "v", "never": "n",
        "stances": [{"id": "s", "rung": ["stranger"], "does": "d", "sounds": "s"}]}


@pytest.mark.parametrize("change, field", [
    ({"switches": ["not a mapping"]}, "switches[0]"),
    ({"stances": [{**GOOD["stances"][0], "when": {"audience": "yes"}}]}, "stances[0].when"),
    ({"stances": [{**GOOD["stances"][0], "when": {"stakes": "hight"}}]}, "stances[0].when"),
    ({"stances": [{**GOOD["stances"][0], "when": {"power": "mine"}}]}, "stances[0].when"),
])
def test_a_mistake_names_its_field(change, field):
    with pytest.raises(PortraitError) as e:
        parse_portrait({**GOOD, **change})
    assert e.value.field.startswith(field)


def test_the_valid_values_load():
    p = parse_portrait({**GOOD, "stances": [{**GOOD["stances"][0], "when": {
        "power": "self", "audience": False, "stakes": "mortal"}}]})
    assert p.stances[0].when == {"power": "self", "audience": False, "stakes": "mortal"}
