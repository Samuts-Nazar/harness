"""Third hardening round, line-by-line review of style, npcgen and the canon modules."""
import json

import pytest

import test_canon_ingest as ci
import test_canon_play as cp
from harness.canon.ingest import Ingestor
from harness.canon.play import CanonPlay
from harness.judge import FakeJudge, JudgeError
from harness.npcgen import infer_sex
from harness.providers import FakeProvider
from harness.style import beat_as_action, foreign_voice


# -- style ---------------------------------------------------------------------------------------
@pytest.mark.parametrize("own, other", [("Ярина", "Яр"), ("Ульфгільд", "Ульф"), ("Ейтнє", "Ейтне"),
                                        ("Рагнвальд", "Рагнар"), ("Аурелія", "Аурелій")])
def test_a_beat_of_the_speaker_is_not_taken_for_someone_with_a_similar_name(own, other):
    line = f"— Не знаю, — {own} відвела очі. — Питай інших."
    assert foreign_voice(line, own, [own, other]) is None
    theirs = f"— Не знаю, — {other} опустив голову. — Питай інших."
    assert foreign_voice(theirs, own, [own, other])


def test_a_word_that_begins_like_a_short_name_is_not_that_person():
    assert foreign_voice("— Ні, — ярко спалахнув і замовк. — Іди.", "Горст", ["Яр"]) is None
    assert foreign_voice("— Ні, — Яра штовхнув ліктем. — Іди.", "Горст", ["Яр"])


def test_a_short_name_inside_another_word_does_not_name_the_actor():
    assert beat_as_action("глянув на ярмарок", "Яр") == "Яр глянув на ярмарок."
    assert beat_as_action("рука Яра здригнулася", "Яр") == "Рука Яра здригнулася."


# -- npcgen --------------------------------------------------------------------------------------
def test_a_mans_trade_that_ends_in_ka_is_a_man():
    assert infer_sex("рибалка", role=True) == "m"
    assert infer_sex("корчмарка", role=True) == "f"


# -- canon in play -------------------------------------------------------------------------------
canon = cp.canon


def test_a_judge_that_did_not_answer_is_not_a_no_for_the_whole_campaign(canon):
    eng, play = cp.engine(), CanonPlay.at(canon, 3, 19, "place:owl")

    class Down(FakeJudge):
        def ask(self, state, questions):
            raise JudgeError("down")

    topic = "The price of ale at the inn"
    assert play.know_from_life(eng, "char:bart", topic, Down()) is None
    assert play.know_from_life(eng, "char:bart", topic,
                               FakeJudge({"background_knowledge": True})) is not None
