"""Isolation around canon knowledge and the turn assistant. Made-up canon store, fakes only."""
import pytest
from canon_fixture import START, make_store

from harness import assistant
from harness.canon import api
from harness.canon.play import CanonPlay, knowledge_as_of
from harness.canon.retrieve import Canon
from harness.judge import FakeJudge, JudgeError
from harness.models import PLAYER
from test_canon_play import engine
from conftest import make_engine


@pytest.fixture()
def canon():
    con, ids = make_store()
    c = Canon(con)
    c.ids = ids
    return c


class NoRelevanceJudge(FakeJudge):
    """Says yes to background knowledge, but cannot compare records."""

    def ask(self, state, questions):
        if any(q.tag == "canon_relevance" for q in questions.values()):
            raise JudgeError("down")
        return super().ask(state, questions)


def test_a_possible_secret_stays_secret_when_it_cannot_be_checked(canon):
    judge = NoRelevanceJudge({"background_knowledge": True})
    assert api.background(canon, "char:bart", "Ярош підкупив капітана", judge=judge,
                          as_of=START) is None


def test_recall_returns_only_what_was_learned_by_then(canon):
    q = "Мірошника знайшли мертвим у лісі"
    assert canon.recall("char:bart", q, START)["events"]
    assert canon.recall("char:bart", q, 1440)["events"] == [], "he had not been told yet"


def test_widely_known_news_is_no_secret(canon):
    """Only what stayed with few people blocks background knowledge."""
    q = "Ярош оголосив у ратуші комендантську годину"
    assert canon.secrets_about("char:bart", q, 10 ** 6) == []


def test_a_persons_own_way_of_knowing_wins_over_the_groups(canon):
    canon.con.execute("INSERT INTO entity(id,type,name) VALUES ('coll:watch','collective','сторожа')")
    canon.con.execute("INSERT INTO canon_knower VALUES (?,?,?,?,?,?,?,?)",
                      (canon.ids["e2"], "char:captain", "witnessed", None, 0, START - 60, "hour", None))
    canon.con.execute("INSERT INTO canon_knower VALUES (?,?,?,?,?,?,?,?)",
                      (canon.ids["e2"], "coll:watch", "rumour", None, 0, START - 60, "hour", None))
    got = knowledge_as_of(canon, "char:captain", START, also=["coll:watch"])
    mine = next(o for o in got if o["event"] == canon.ids["e2"])
    assert mine["holder"] == "char:captain" and mine["channel"] == "witnessed"


def _install(canon, *entities):
    eng = engine()
    play = CanonPlay.at(canon, 3, 19, "place:owl")
    play.install(eng, list(entities))
    return eng


def test_an_unnamed_canon_person_is_acquainted_with_nobody(canon):
    """The captain has no name in the books: sharing a scene with Ярош before the start gives
    neither the other's name."""
    eng = _install(canon, "char:yarosh", "char:captain")
    assert not eng.names.knows("captain", "yarosh")


def test_people_who_meet_only_after_the_start_are_strangers(canon):
    """Барт and Ярош take part in the same event, but it has not happened yet."""
    for who, role in (("char:bart", "listener"), ("char:yarosh", "actor")):
        canon.con.execute("INSERT INTO canon_participant VALUES (?,?,?)",
                          (canon.ids["e5"], who, role))
    eng = _install(canon, "char:bart", "char:yarosh")
    assert not eng.names.knows("bart", "yarosh")


def test_the_assistant_is_not_told_what_the_player_character_did_not_perceive():
    eng, _ = make_engine({})
    eng.log.append("utterance", game_time=0, location="Inn", participants=["bard"],
                   witnesses=["bard", "innkeeper"],
                   payload={"speaker": "bard", "text": "The gold is under the hearth."})
    assert "hearth" not in assistant.context(eng).user
