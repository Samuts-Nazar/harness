"""Bugs found by the independent review of the hardening round (reports/hardening/review1.md).
Fakes only."""
import pytest

from harness.db import connect
from harness.eventlog import EventLog
from harness.models import PLAYER, CharacterProfile
from harness.names import Names


# -- a name is a capitalised word: an ordinary word is not masked as somebody's name --------------
def _names(name):
    return Names(EventLog(connect()), {"x": CharacterProfile("x", name, appearance="незнайомець")})


@pytest.mark.parametrize("name,text", [
    ("Марко", "Він кинув на стіл срібну марку, а потім ще дві марки."),
    ("Іскра", "З вогнища летіли іскри."),
    ("Лис", "Біля лісу майнув лис."),
    ("Мороз", "Надворі мороз."),
])
def test_an_ordinary_word_is_not_taken_for_a_name(name, text):
    n = _names(name)
    assert n.mask(PLAYER, text) == text
    assert n.unknown_mentioned(PLAYER, text) == []


@pytest.mark.parametrize("name,form", [
    ("Марко", "Марка"), ("Марко", "МАРКА"), ("Сержант Ґрім", "сержанта Ґріма"),
    ("горст", "горста"),
])
def test_a_name_with_a_lower_case_title_is_still_masked(name, form):
    assert _names(name).mask(PLAYER, f"Я бачив {form}.") == "Я бачив незнайомець."


def test_a_name_the_player_types_without_the_capital_still_counts():
    assert _names("Марко").mentions("привіт, марко", typed=True) == ["x"]


def test_the_style_sheets_oath_about_demons_is_not_the_player_character():
    """The shipped case: the Vizima player is called «Демон», and the style sheet in every NPC
    prompt says «на всіх демонів»."""
    n = Names(EventLog(connect()), {PLAYER: CharacterProfile(PLAYER, "Демон", appearance="чужинець")})
    assert n.mask("innkeeper", "«на всіх демонів»") == "«на всіх демонів»"
    assert n.mask("innkeeper", "Прийшов Демон.") == "Прийшов чужинець."
