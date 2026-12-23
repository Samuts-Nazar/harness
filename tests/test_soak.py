"""Short seeded runs of the long random sessions (tests/soak.py). The long ones:
`python -m tests.soak --seed N --turns 300` (see the module)."""
import pytest
import soak

from harness.context import ContextBuilder
from harness.eventlog import EventLog


@pytest.mark.parametrize("seed,turns,start,mode", [
    (1, 30, "default", "engine"), (2, 15, "vizima", "engine"), (3, 15, "package", "engine"),
    (4, 10, "canon", "engine"), (5, 15, "default", "game"),
])
def test_a_short_random_session_keeps_the_invariants(tmp_path, seed, turns, start, mode):
    report = soak.run(seed, turns, start, mode, root=tmp_path)
    assert report["turns"] == turns


def test_the_soak_catches_a_missing_retraction_cascade(tmp_path, monkeypatch):
    monkeypatch.setattr(EventLog, "descendants", lambda self, event_id: [])
    with pytest.raises(soak.Violation, match="retracted"):
        soak.run(1, 60, "default", root=tmp_path)


def test_the_soak_catches_a_missing_knowledge_filter(tmp_path, monkeypatch):
    monkeypatch.setattr(ContextBuilder, "player_can_know", staticmethod(lambda f: True))
    with pytest.raises(soak.Violation, match="allowed only to"):
        soak.run(1, 30, "default", root=tmp_path)
