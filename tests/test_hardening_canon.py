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


# ---- hand or subagent written JSON with wrong value types -------------------------------------
def _ingest(tmp_path, entities, window, **extra):
    import json

    from harness.canon import ingest
    src = tmp_path / "src.txt"
    src.write_text("Вигадана розповідь.\nОлеся прийшла до млина на світанку.\n", encoding="utf-8")
    d = tmp_path / "json"
    d.mkdir()
    (d / "entities.json").write_text(json.dumps({"entities": entities}, ensure_ascii=False), encoding="utf-8")
    (d / "window_1-2.json").write_text(json.dumps(window, ensure_ascii=False), encoding="utf-8")
    ing = ingest.Ingestor(None, "json", src, tmp_path / "x.db", json_dir=d, first=1, last=2,
                          chapters=[(1, "A")], log=lambda s: None, **extra)
    rep = ing.run()
    return rep, Canon(tmp_path / "x.db")


def test_wrong_value_types_in_extraction_json_are_dropped_not_fatal(tmp_path):
    ents = [{"id": "char:olesia", "name": "Олеся", "aliases": "Леся", "knows": 5, "member_of": 7,
             "type": ["person"]},
            {"id": "char:taras", "name": "Тарас", "aliases": 3},
            {"id": "char:taras", "name": "Тарас", "aliases": [["Тарасик"], "мірошник"]},
            {"id": "place:mill", "name": "млин"}]
    good = {"what": "Олеся arrives at the mill.", "ekind": "arrival", "loudness": 0.1, "lines": [2],
            "quote": "Олеся прийшла до млина",
            "participants": [{"entity": "char:olesia", "role": "actor"}],
            "knowers": [{"entity": "char:olesia", "channel": "witnessed"}]}
    bad = {"what": "Something odd.", "ekind": ["x"], "loudness": [1], "confidence": {}, "lines": 2,
           "quote": 4, "place": ["place:mill"], "time": {"kind": "day", "day": 1, "part": ["dawn"]},
           "participants": [{"entity": ["char:olesia"]}, {"entity": "char:olesia", "role": ["actor"]}, 5],
           "knowers": [{"entity": "char:olesia", "channel": ["told"]},
                       {"entity": "char:taras", "channel": "told", "source": {"id": "x"}}, {"entity": {}}],
           "reactions": [{"party": {}}, {"party": "char:taras", "reaction": [], "attitude": []}]}
    odd = {"what": "Long ago.", "lines": [2], "participants": 4, "knowers": "all", "reactions": 1,
           "time": {"kind": "before", "years_before": 1e300}}
    rep, c = _ingest(tmp_path, ents, {"events": [good, bad, odd], "new_entities": []})
    assert rep["counts"]["canon_event"] == 3 and rep["counts"]["entity"] == 3
    aliases = {r[0] for r in c.con.execute("SELECT alias FROM canon_alias")}
    assert "Леся" in aliases and "мірошник" in aliases and "Л" not in aliases
    assert c.name("char:olesia") == "Олеся"


# ---- second ingestion stage -------------------------------------------------------------------
def test_refine_keeps_the_time_of_something_only_learned_by_a_later_statement(tmp_path):
    from harness.canon.chunk import Para
    from harness.canon.refine import Refiner
    from harness.canon.timeline import Scene
    con, ids = make_store(tmp_path / "src.db")
    con.close()
    r = Refiner(None, "m", tmp_path / "src.db", tmp_path / "out.db", [Para(1, "Вигадано.", 0, "c")],
                [Scene(1, 1, 1, 1, "noon", None)], raw_dir=tmp_path / "raw", log=lambda s: None)
    r.code_knower_rules()
    batch = [e for e in r.events() if e["id"] == ids["e4"]]
    # in e4 somebody states what happened in e3, which Барт did not see
    r._apply_knowers(batch, {"events": [{"id": ids["e4"], "presupposes": [
        {"event": ids["e3"], "person": "char:bart", "via": "char:yarosh"}]}]})
    q = "SELECT learned_t FROM canon_knower WHERE event_id=? AND entity='char:bart'"
    stated = r._event_t(ids["e4"])
    assert r.con.execute(q, (ids["e3"],)).fetchone()[0] == stated
    r.code_knower_rules()                      # run() applies the code rules again afterwards
    assert r.con.execute(q, (ids["e3"],)).fetchone()[0] == stated


def test_a_rejected_npc_line_is_retried_without_the_canon_text():
    """The guard reads all of canon, also the future and other people's secrets: none of it may
    reach the speaker's prompt."""
    from conftest import diff, narr
    from harness.judge import FakeJudge
    from harness.models import PLAYER, CharacterProfile, Scene
    from harness.pipeline import Engine, ModelConfig
    from harness.providers import FakeProvider

    class Guard:
        def refresh(self, eng):
            pass

        def check(self, text, kind, speaker=None):
            return "contradicts canon: SECRET-OF-THE-ELDER" if "живим" in text else None

    models = ModelConfig()
    prov = FakeProvider({models.narrator: [narr("Корчмар витирає кухоль.", speakers=["bart"])],
                         models.npc: ["Мірошника бачили живим.", "Нічого не знаю."],
                         models.extractor: [diff()]})
    eng = Engine(prov, [CharacterProfile(PLAYER, "Рагнар", "Мандрівник."), CharacterProfile("bart", "Барт", "Корчмар.")],
                 Scene("корчма", (PLAYER, "bart"), time=0), models=models, judge=FakeJudge({}),
                 narration="json", record_language=None, dialogue="classic")
    eng.canon_guard = Guard()
    eng.turn("Питаю про мірошника.")
    assert "canon_drift_rejected" in [n["kind"] for n in eng.devlog]
    retry = [m for model, m in prov.calls if model == models.npc][1]
    assert "contradicts" in str(retry) and "SECRET-OF-THE-ELDER" not in str(retry)


def test_a_mention_is_a_canon_person_only_by_a_form_of_the_whole_word():
    from harness.canon.play import CanonCast, CanonPlay
    con, _ = make_store()
    cast = CanonCast(CanonPlay.at(Canon(con), 3, 19, "place:owl"))
    # «корчма» is the inn; «корчмар» (Барт) only shares its letters
    for mention in ("дівчина з корчми", "господиня корчми", "жінка біля корчми"):
        assert cast.identify(mention) is None, mention
    for mention, who in [("корчмар", "char:bart"), ("корчмареві", "char:bart"), ("Барту", "char:bart"),
                         ("Яроша", "char:yarosh"), ("старості", "char:yarosh"), ("Мірка", "char:mirko")]:
        assert cast.identify(mention) == who, mention


def test_people_admitted_before_a_reopen_are_still_acquainted_by_canon():
    from harness.canon.play import CanonCast, CanonPlay
    c, _ = _canon()
    eng = _engine()
    CanonCast(CanonPlay.at(c, 3, 19, "place:owl")).admit(eng, "char:bart")
    again = CanonCast(CanonPlay.at(c, 3, 19, "place:owl"))     # reopened: a fresh bridge
    mirko = again.admit(eng, "char:mirko")
    assert eng.names.knows(mirko, "bart") and eng.names.knows("bart", mirko)
