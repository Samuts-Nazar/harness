"""One spelling per character name, applied in code (decisions: "one canonical form per name"):
a model's near-spelling («Зоска» for «Зоська») would otherwise slip past the name mask and show a
name the player character has not learned. Fake providers only."""
from __future__ import annotations

import pytest

from conftest import narr
from harness.glossary import Glossary
from harness.models import PLAYER, CharacterProfile, Scene
from harness.pipeline import Engine, ModelConfig
from harness.providers import FakeProvider

SEEN = "жінка з ринку"
PROFILES = [
    CharacterProfile(PLAYER, "Рагнар", "Мандрівник.", appearance="молодий незнайомець"),
    CharacterProfile("zoska", "Зоська", "Торговка.", appearance=SEEN),
    CharacterProfile("grim", "Сержант Ґрім", "Сержант.", appearance="кремезний сержант"),
    CharacterProfile("olha", "Ольга", "Ткаля.", appearance="ткаля"),
    CharacterProfile("elf", "Лорєль", "Ельф.", appearance="стрункий ельф"),
]


def make(script=None, profiles=PROFILES, glossary=None):
    scene = Scene("Inn", tuple(p.id for p in profiles), time=0)
    return Engine(FakeProvider(script=script or {}), profiles, scene, models=ModelConfig(),
                  narration="json", record_language=None, glossary=glossary)


@pytest.mark.parametrize("before, after", [
    ("Зоска дивиться на нього.", "Зоська дивиться на нього."),
    ("Він кивнув Зоскою названій жінці.", "Він кивнув Зоською названій жінці."),
    ("Кіт треться об Зоску, а Зоски нема.", "Кіт треться об Зоську, а Зоськи нема."),
    ("Прийшов Грім.", "Прийшов Ґрім."),
])
def test_a_near_spelling_becomes_the_canonical_name(before, after):
    assert make()._fix_names(before, "narration") == after


@pytest.mark.parametrize("text", [
    "Зоська стоїть, а з нею Ольга.",          # already right
    "Грім прокотився над містом.",            # an ordinary word opening a sentence
    "— Ну? Грім би мене побив!",
    "Він почув грім і слово «зоска».",        # lower case is never a name
    "Зоскалений пес загарчав.",               # a longer word
    "Сержант мовчить.",
    "Нема Лорєля, нема й Лорєлю.",            # how «Лорєль» declines
])
def test_ordinary_words_are_left_alone(text):
    assert make()._fix_names(text, "narration") == text


def test_another_person_with_the_similar_name_keeps_it():
    two = [*PROFILES, CharacterProfile("other", "Зоска", "Праля.", appearance="праля")]
    text = "Зоска гукає Зоську."
    assert make(profiles=two)._fix_names(text, "narration") == text


def test_the_glossary_still_applies():
    g = Glossary.from_dict({"entries": [{"canonical": "Горст", "latin": ["Horst"]}]})
    assert make(glossary=g)._fix_names("Horst і Зоска.", "record") == "Горст і Зоська."


@pytest.mark.parametrize("form", ["Зосьці", "Ользі"])
def test_the_mask_knows_the_dative_of_the_name(form):
    eng = make()
    assert form not in eng.names.mask(PLAYER, f"Він дав гріш {form}.")


def test_narration_with_a_near_spelling_never_shows_the_unlearned_name():
    bad = narr("Зоска дивиться на нього.", speakers=[])
    eng = make({"narrator": [bad] * 3, "npc": [], "extractor": []})
    out = eng._narrate("Дивлюся.")
    assert "Зос" not in out.description and SEEN.lower() in out.description.lower(), out.description
