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


def test_a_knower_row_without_a_time_is_not_knowledge_before_the_event():
    c, ids = _canon()
    c.con.execute("UPDATE canon_knower SET learned_t=NULL WHERE event_id IN (?,?)", (ids["e3"], ids["e4"]))
    q = "комендантську годину в ратуші"
    assert ids["e4"] not in [e["id"] for e in c.recall("char:yarosh", q, START)["events"]]
    assert c.recall("char:yarosh", q, START)["n_known"] == 1
    assert ids["e4"] in [e["id"] for e in c.recall("char:yarosh", q, 10 ** 6)["events"]]
    assert c.secrets_about("char:yarosh", "Ярош підкупив капітана", 0) != [], "not known before it happens"


def test_a_persons_own_way_of_knowing_wins_over_their_groups():
    c, ids = _canon()
    c.con.execute("INSERT INTO canon_knower VALUES (?,?,?,?,?,?,?,?)",
                  (ids["e3"], "coll:guards", "hearsay", "char:bart", 0, START, "hour", None))
    ev = c.recall("char:captain", "Ярош підкупив капітана", START)["events"]
    got = next(e for e in ev if e["id"] == ids["e3"])
    assert got["how_known"] == "witnessed" and got["source"] is None


def test_someone_who_learns_an_event_days_later_is_not_told_when_it_happens():
    from harness.canon.play import CanonPlay
    from harness.world.canon_adapter import PlayCanon
    c, ids = _canon()
    later = scheduled_events(c, START)[0].t + 2 * 1440   # the book has Барт told two days after
    c.con.execute("INSERT INTO canon_knower VALUES (?,?,?,?,?,?,?,?)",
                  (ids["e4"], "char:bart", "told", "char:yarosh", 2 * 1440, later, "day", None))
    play = CanonPlay.at(c, 3, 19, "place:owl")
    ev = next(e for e in PlayCanon(play, None).scheduled(0, 10 ** 6) if e.id == str(ids["e4"]))
    assert "yarosh" in ev.knowers and "guards" in ev.knowers
    assert "bart" not in ev.knowers, "he hears of it through the world's news, or not at all"
