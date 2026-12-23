"""A package person's `attitude` seeds the starting rung: a negated friendliness one word further
away, or «друга» meaning "second", must not make them an ally (deferred minor of portraits)."""
from __future__ import annotations

import pytest

from app.newgame import rung_seed


@pytest.mark.parametrize("attitude, rung", [
    ("не дуже дружня", "client"),
    ("не надто прихильний", "client"),
    ("це його друга дружина, холодна", "client"),
    ("дуже дружня", "ally"),
    ("твій друг", "ally"),
    ("вважає тебе за друга", "ally"),
    ("не ворог, дружній", "ally"),
])
def test_the_rung_follows_what_the_attitude_says(attitude, rung):
    assert rung_seed({"knows_player": True, "attitude": attitude}) == rung
