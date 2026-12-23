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
