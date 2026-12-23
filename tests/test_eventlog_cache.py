"""An event row never changes: the log decodes it once, so a long campaign's turns do not get
slower by decoding its whole history again and again."""
import json

from harness import eventlog
from harness.db import connect


def _log(n=20):
    log = eventlog.EventLog(connect())
    for i in range(n):
        log.append("action", game_time=i, location="Inn", witnesses=["a"], payload={"text": "t"})
    return log


def test_reading_the_log_again_decodes_nothing(monkeypatch):
    log = _log()
    log.active()
    calls = []
    real = json.loads
    monkeypatch.setattr(eventlog.json, "loads", lambda s: calls.append(s) or real(s))
    assert len(log.active()) == 20 and log.get(3).payload == {"text": "t"}
    assert not calls


def test_a_caller_cannot_change_what_the_log_says():
    log = _log(2)
    log.active()[0].payload["text"] = "changed"
    log.get(1).payload["more"] = 1
    assert log.get(1).payload == {"text": "t"}
    log.rollback(1)
    assert [e.id for e in log.active()] == [2] and log.get(1).witnesses == ("a",)


def test_rewriting_the_memory_files_does_not_reread_the_log_for_every_event(tmp_path):
    """The files are rewritten after every turn: with one query per event and place a long
    campaign spends most of a turn on them."""
    from conftest import make_engine

    def queries(n):
        eng, _ = make_engine({}, campaign_dir=tmp_path / str(n))
        for i in range(n):
            ev = eng.log.append("action", game_time=i, location="Inn", payload={"text": "t"})
            eng.facts.add_campaign(f"f{i}", source_event_id=ev.id, game_time=0, location="Inn",
                                   notability=0.3, knowers=[("bard", "witnessed")])
        seen = []
        eng.conn.set_trace_callback(lambda q: "FROM events" in q and seen.append(q))
        eng.refresh_memory()
        eng.conn.set_trace_callback(None)
        assert (tmp_path / str(n) / "memory" / "events").is_dir()
        return len(seen)

    assert queries(30) == queries(5)


def test_a_frozen_read_sees_nothing_stale_afterwards():
    log = _log(2)
    with log.frozen():
        assert len(log.active()) == len(log.active()) == 2
    log.append("action", game_time=9, location="Inn")
    log.rollback(1)
    assert [e.id for e in log.active()] == [2, 3]
