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


def _engine():
    from harness.judge import FakeJudge
    from harness.models import PLAYER, CharacterProfile, Scene
    from harness.pipeline import Engine, ModelConfig
    from harness.providers import FakeProvider
    return Engine(FakeProvider(), [CharacterProfile(PLAYER, "Рагнар", "Мандрівник.")],
                  Scene("корчма", (PLAYER,), time=0), models=ModelConfig(), judge=FakeJudge({}),
                  narration="json", record_language=None)


def test_life_knowledge_of_one_topic_is_not_returned_for_another():
    from harness.canon.play import CanonPlay
    from harness.judge import FakeJudge
    c, _ = _canon()
    eng, play = _engine(), CanonPlay.at(c, 3, 19, "place:owl")
    play.ensure_character(eng, "char:bart")
    yes = FakeJudge({"background_knowledge": True})
    first = play.know_from_life(eng, "char:bart", "The price of ale at the inn", yes,
                                phrase=lambda p: "A barrel costs about the same every autumn.")
    assert first is not None
    no = FakeJudge({"background_knowledge": False})
    assert play.know_from_life(eng, "char:bart", "The siege of the eastern fort", no) is None
    assert len(no.asked) == 1, "a different topic is its own question"
    # the same topic is still not asked twice, even though the stored sentence is rephrased
    again = play.know_from_life(eng, "char:bart", "price of ale", no)
    assert again is not None and again.text == first.text and len(no.asked) == 1


def test_one_no_does_not_silence_every_topic_sharing_a_small_word():
    from harness.canon.play import CanonPlay
    from harness.judge import FakeJudge
    c, _ = _canon()
    eng, play = _engine(), CanonPlay.at(c, 3, 19, "place:owl")
    play.ensure_character(eng, "char:bart")
    assert play.know_from_life(eng, "char:bart", "The siege of the eastern fort",
                               FakeJudge({"background_knowledge": False})) is None
    yes = FakeJudge({"background_knowledge": True})
    assert play.know_from_life(eng, "char:bart", "The harvest in the valley", yes) is not None


def test_a_person_only_talked_about_is_not_placed_at_the_talk():
    from harness.canon.play import CanonCast, CanonPlay
    from harness.scene_cast import HERE, UNKNOWN
    con, ids = make_store()
    # the elder is the subject of the night report in the wood (e2); he is not there
    con.execute("INSERT INTO canon_participant VALUES (?,?,?)", (ids["e2"], "char:mirko", "subject"))
    cast = CanonCast(CanonPlay.at(Canon(con), 2, 23, "place:wood"))
    w = cast.whereabouts("char:mirko", 0, None, "старий ліс")
    assert w.status != HERE and "старий ліс" not in (w.reason or "")
    assert w.status != UNKNOWN and "Під Совою" in w.reason   # what is known: the tavern, 4 h ago


def test_usual_place_in_the_life_context_is_not_taken_from_the_future():
    from harness.canon.play import _life_context
    c, _ = _canon()
    assert "Usual place: ?" in _life_context(c, "char:yarosh", as_of=0)
    assert "Usual place: ратуша" in _life_context(c, "char:yarosh", as_of=START)
