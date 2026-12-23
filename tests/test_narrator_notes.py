"""Why a draft was rejected is told to the narrator without names the player never learned."""
from types import SimpleNamespace

from conftest import make_engine

from harness.models import PLAYER, CharacterProfile


def test_the_cast_note_to_the_narrator_masks_an_unknown_name():
    eng, provider = make_engine({"narrator": ["A man walks in.", "The room is quiet."]},
                                narration="prose", present=(PLAYER,))
    eng.profiles["smith"] = CharacterProfile("smith", "Zdenko", "A smith.",
                                             appearance="a broad man")
    reviews = ["Zdenko is at the market now, not here. Rewrite it without them.", None]
    eng.scene_cast = SimpleNamespace(review=lambda _eng, _text: SimpleNamespace(
        reject=reviews.pop(0), people=[], absent=[], admit=[]))
    eng._narrate("I wait.")
    second = "\n".join(m["content"] for m in provider.calls[-1][1])
    assert "a broad man is at the market now" in second
    assert "Zdenko" not in second
