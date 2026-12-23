"""Hardening of the canon layer. Invented store (tests/canon_fixture.py), fakes only."""
from canon_fixture import START, make_store

from harness.canon.play import judge_event, scheduled_events
from harness.canon.retrieve import Canon


def _canon():
    con, ids = make_store()
    return Canon(con), ids


def test_a_missing_new_summary_is_not_the_word_none():
    c, _ = _canon()
    ev = scheduled_events(c, START)[0]
    for reply in ('{"outcome": "differently", "reason": "r", "new_summary": null}',
                  '{"outcome": "differently", "reason": "r"}',
                  '{"outcome": "differently", "reason": "r", "new_summary": "  "}'):
        v = judge_event(c, ev, ["x"], judge=lambda p: reply, at_t=0)
        assert v.outcome == "differently" and v.new_summary is None, reply
