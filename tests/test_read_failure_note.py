"""A read that could not run is not "nothing is there": the narrator must not be told that the
book or the laptop holds nothing about it (deferred minor of the outsider campaign, task 6)."""
from __future__ import annotations

import pytest

from conftest import make_engine
from harness import readable


@pytest.mark.parametrize("why", [readable.COULD_NOT_READ, readable.NO_FILE])
def test_a_technical_failure_is_not_told_as_nothing_found(why):
    eng, _ = make_engine({})
    note = eng._read_note(readable.ReadResult(why, item="нотатник"))
    assert "found nothing" not in note and "could not" in note, note


def test_an_empty_search_is_still_told_as_nothing_found():
    eng, _ = make_engine({})
    note = eng._read_note(readable.ReadResult(readable.NOTHING_FOUND, item="нотатник"))
    assert "found nothing" in note
