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


def _refine(tmp_path, replies):
    con, ids = make_store(tmp_path / "src.db")
    con.close()
    paras = [Para(1, "Вигадана сцена в корчмі.", 0, "c")]
    r = Refiner(FakeProvider({"m": [json.dumps(x(ids)) for x in replies]}), "m", tmp_path / "src.db",
                tmp_path / "out.db", paras, [timeline.Scene(1, 1, 1, 1, "noon", None)], raw_dir=tmp_path / "raw",
                log=lambda s: None)
    return r, ids


def test_refine_runs_all_passes_and_the_checks_read_the_result(tmp_path):
    empty = lambda ids: {"events": []}  # noqa: E731
    r, ids = _refine(tmp_path, [empty] * 4)
    rep = r.run()
    assert rep["counts"]["canon_event"] == 5 and rep["model_calls"] == 4
    out = check.checks(str(tmp_path / "out.db"))
    assert out["events"] == 5 and out["no_knowers"] == 0
    assert "Барт" in check.dump(str(tmp_path / "out.db"))


def test_refine_drops_wrongly_typed_reply_values(tmp_path):
    """The replies are cached on disk before they are applied: a crash here would repeat on every rerun."""
    places = lambda ids: {"events": [{"id": [1]}, {"id": ids["e1"], "place": ["x"], "new_place": 5, "inside": {}}]}  # noqa: E731
    knowers = lambda ids: {"events": [{"id": [1]}, {"id": ids["e4"], "add": 3, "drop": [{"entity": ["x"]}], "presupposes": [{"person": {}}]},  # noqa: E731
                                      {"id": ids["e5"], "add": [{"entity": ["char:bart"], "channel": "told"},
                                                                {"entity": "char:bart", "channel": "told", "source": []}],
                                       "presupposes": [{"person": "char:bart", "event": ids["e1"], "via": {}}]}]}
    gist = lambda ids: {"events": [{"id": {}, "gist": "x"}, {"id": ids["e1"], "gist": "Текст.", "keywords": 7}]}  # noqa: E731
    reactions = lambda ids: {"events": [{"id": {}}, {"id": ids["e1"], "reactions": [{"party": "char:bart", "reaction": []}]},  # noqa: E731
                                        {"id": ids["e2"], "reactions": 4}]}
    r, ids = _refine(tmp_path, [places, knowers, gist, reactions])
    rep = r.run()
    assert rep["counts"]["canon_event"] == 5
    assert r.con.execute("SELECT gist_uk FROM canon_event WHERE id=?", (ids["e1"],)).fetchone()[0] == "Текст."
