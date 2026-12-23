"""Hardening of the story-day timeline and the second ingestion stage (fake provider, made-up text)."""
import json

import pytest
from canon_fixture import make_store

from harness.canon import check, timeline
from harness.canon.chunk import Para
from harness.canon.refine import Refiner
from harness.providers import FakeProvider


@pytest.mark.parametrize("bad", [0, -2, True, 10 ** 30])
def test_an_arbiter_day_that_is_no_story_day_is_ignored(bad):
    paras = [Para(1, "Вигадана сцена.", 0, "c"), Para(2, "Ще одна сцена.", 0, "c")]

    def reply(a, b):
        return json.dumps({"scenes": [{"from_line": i, "to_line": i, "day_lo": d, "part": "noon"}
                                      for i, d in ((1, a), (2, b))]})
    arb = json.dumps({"scenes": [{"index": 0, "day_lo": bad, "day_hi": bad}]})
    prov = FakeProvider({"m1": [reply(1, 1)], "m2": [reply(2, 1)], "arb": [arb] * 6})
    scenes, _ = timeline.build(prov, ("m1", "m2"), "arb", paras)
    assert [s.day_lo for s in scenes] == [1, 1]
