"""Hardening of the turn loop: rollback completeness, cut-ins, corrections. Fakes only."""
import pytest

from harness.judge import FakeJudge
from harness.models import ACTION as ACTION_EVENT, INTERRUPTION, PLAYER, SCENE_ENTRY, UTTERANCE, Scene
from harness.outcome import CHARACTER_DEATH, OUTCOME, CampaignEnded
from harness.pipeline import Engine, ExtractionRejected, InterruptionError
from harness.player_input import split_input
from harness.providers import FakeProvider, ProviderError
from harness.streaming import InterruptHandle
from conftest import PROFILES, change, diff, fact, make_engine, narr

LINE = "I saw the stranger near the well and he carried a black sword"


def _script(lines=(LINE,), extractor=None, n=4):
    return {"narrator": ["N."] * n, "npc": list(lines),
            "extractor": list(extractor or [diff()] * n)}


def cut_after(eng, k, text="hello", **kw):
    h, count = InterruptHandle(), []

    def on_word(npc, w):
        count.append(w)
        if len(count) == k:
            h.request()

    return eng.turn(text, handle=h, on_word=on_word, speakers=["innkeeper"], **kw)


# -- a replaced cut line takes its interruption with it ----------------------------------------
def test_model_error_on_a_cut_line_drops_its_interruption_and_unsaid_intent():
    eng, _ = make_engine(_script(lines=(LINE, "Nothing to say.")))
    res = cut_after(eng, 4)
    eng.model_error(res.utterances[0].id, "he never saw anyone")
    assert eng.intents.pending("innkeeper") == [], "the unsaid rest of a removed line"
    assert eng.log.active([INTERRUPTION]) == []
    assert not [f for f in eng.facts.visible_to("bard", eng.scene.time) if "interrupted" in f.content]


# -- a correction settles the slow lane first --------------------------------------------------
def _drawn_sword():
    return diff(changes=(change("innkeeper", "equipment", "add", "a knife", "innkeeper"),))


@pytest.mark.parametrize("correct", [
    lambda eng, line: eng.model_error(line, "he has no knife"),
    lambda eng, line: eng.interrupt_retroactive(2),
    lambda eng, line: eng.challenge_line(line, "he could not know"),
], ids=["model_error", "cut", "challenge"])
def test_a_correction_before_settle_leaves_nothing_of_the_removed_line(correct):
    eng, _ = make_engine(_script(lines=("Look at my knife there", "Nothing."),
                                 extractor=[_drawn_sword(), diff(), diff()]),
                         judge=FakeJudge({"knowledge_channel": "none"}))
    eng.facts.add_canon("The inn is old.", knowers=[("innkeeper", "told")])
    res = eng.turn("hello", speakers=["innkeeper"], defer_slow=True)
    correct(eng, res.utterances[0].id)
    eng.settle()
    assert ("equipment", "a knife") not in eng.live.snapshot().get("innkeeper", {})


# -- a failed slow lane undoes all of the turn, as a failed fast lane does ----------------------
def test_failed_slow_lane_gives_back_the_reading_minutes(tmp_path, monkeypatch):
    import test_readable as tr

    monkeypatch.setattr(tr.readable, "DATA_DIR", tmp_path)
    tr.book(tmp_path)
    eng, _ = tr.engine(tmp_path, {"narrator": ["N."], "npc": ["Ага."],
                                  "extractor": ["broken", "broken"],
                                  "reader": [tr.TERMS, tr.READER_OK]}, {"read_intent": True})
    tr.give(eng, content={"file": "book.txt"})
    t0 = eng.scene.time
    with pytest.raises(ExtractionRejected):
        eng.turn("*читаю нотатник про джинів*", speakers=["innkeeper"])
    assert eng.scene.time == t0


def test_failed_slow_lane_puts_a_walk_in_back_where_it_was():
    import test_scene_cast as sc

    eng, *_ = sc.make(["Мірра заходить із вулиці."], ["Мірра"],
                      extractor_tail=["none", "broken", "broken"])
    eng.scene.outside = ("myrra",)
    eng.acquaint(PLAYER, "myrra")
    with pytest.raises(ExtractionRejected):
        eng.turn("*Озираюсь.*")
    assert eng.scene.present == (PLAYER, "horst") and eng.scene.outside == ("myrra",)


def test_failed_slow_lane_drops_the_passer_by_it_made():
    import test_scene_cast as sc

    eng, *_ = sc.make(["Увійшов худий хлопчик-посильний."], ["худий хлопчик-посильний"],
                      extractor_tail=["none", "broken", "broken"])
    before = set(eng.profiles)
    with pytest.raises(ExtractionRejected):
        eng.turn("*Озираюсь.*")
    assert set(eng.profiles) == before and eng.scene.present == (PLAYER, "horst")


# -- a line that was never said leaves no line in the log --------------------------------------
def test_a_cut_before_the_first_word_keeps_the_last_said_line_correctable():
    eng, _ = make_engine(_script(lines=("Short line.", "Never heard words.", "Again.")))
    h = InterruptHandle()

    def on_word(npc, w):
        if w == "line.":
            h.request()

    res = eng.turn("hello", speakers=["innkeeper", "bard"], handle=h, on_word=on_word)
    assert res.interrupted
    assert [u.payload["speaker"] for u in res.utterances] == ["innkeeper"]
    assert eng.last_world_output().id == res.utterances[0].id
    assert [e.payload["text"] for e in eng.intents.pending("bard")] == ["Never heard words."]
    assert not eng.log.active([INTERRUPTION]), "nobody was heard to be cut off"
    assert eng.model_error(res.utterances[0].id, "not like that").regenerated


def test_an_empty_model_answer_is_not_a_spoken_line():
    eng, _ = make_engine(_script(lines=("",)))
    res = eng.turn("hello", speakers=["innkeeper"])
    assert res.utterances == [] and eng.log.last_npc_utterance() is None


def test_a_cut_in_while_a_gesture_is_written_writes_no_gesture():
    import test_exchange as ex

    eng, prov, _ = ex.make(["Киває."], ["horst"], ["gesture"])
    ex.seed(eng)
    h, real = InterruptHandle(), prov.complete

    def complete(model, messages):
        if model == "npc":
            h.request()
        return real(model, messages)

    prov.complete = complete
    res = eng.turn("Ну?", handle=h)
    assert res.interrupted and res.stop_reason == "interrupted"
    assert res.exchange == [] and not [e for e in eng.log.active([ACTION_EVENT])
                                       if e.payload.get("gesture")]


# -- a replacement line is written like any line: speech apart, beats as actions ----------------
BOOK = "— Hm, — Innkeeper glanced at the door. — Ten orens."


@pytest.mark.parametrize("replace_it", ["cut", "model_error"])
def test_a_replacement_line_keeps_its_speech_and_beats(replace_it):
    import test_style as st

    eng, _ = st.engine({"narrator": ["N."], "extractor": ["none", "manner", diff(), "manner", diff()],
                        "npc": [BOOK, BOOK]})
    res = eng.turn("How much?", speakers=["innkeeper"])
    old = res.utterances[0]
    if replace_it == "cut":
        new = eng.interrupt_retroactive(len(BOOK.split()) - 1)
    else:
        new = eng.log.get(eng.model_error(old.id, "too cheap").new_event)
    assert new.payload["speech"].startswith("Hm")
    mine = [a for a in eng.log.active([ACTION_EVENT]) if a.payload.get("by") == "innkeeper"]
    assert [a.cause_id for a in mine] == [new.id]
    assert "glanced at the door" in mine[0].payload["text"]


# -- a correction that was made does not fail on its bookkeeping --------------------------------
@pytest.mark.parametrize("correct", ["cut", "model_error", "narration"])
def test_a_correction_stands_when_the_extractor_is_unreachable(correct):
    eng, _ = make_engine(_script(lines=(LINE, "Nothing."),
                                 extractor=[diff(), ProviderError("down"), diff()]))
    if correct == "narration":
        res = eng.turn("hello", speakers=[])
        old = eng.last_world_output()
        assert eng.model_error(old.id, "wrong").new_event == eng.last_world_output().id
        return
    res = eng.turn("hello", speakers=["innkeeper"])
    old = res.utterances[0]
    new = (eng.interrupt_retroactive(2).id if correct == "cut"
           else eng.model_error(old.id, "wrong").new_event)
    assert new == eng.log.last_npc_utterance().id != old.id


# -- a failed correction leaves the story as it was ---------------------------------------------
def _state_of(eng):
    t = 10**6
    return ({c: sorted(f.content for f in eng.facts.visible_to(c, t))
             for c in (PLAYER, "innkeeper", "bard")},
            eng.live.snapshot(), [e.payload["text"] for e in eng.intents.pending("innkeeper")],
            sorted(e.type for e in eng.log.active()), sorted(f.content for f in eng.facts.all_campaign(t)))


@pytest.mark.parametrize("correct", ["model_error", "challenge"])
def test_a_failed_regeneration_keeps_what_the_old_line_taught(correct):
    d = diff(fact("The well is poisoned", "innkeeper"),
             changes=(change("innkeeper", "equipment", "add", "a knife", "innkeeper"),))
    eng, _ = make_engine(_script(lines=(LINE, ProviderError("down")), extractor=[d]),
                         judge=FakeJudge({"knowledge_channel": "none"}))
    eng.facts.add_canon("The inn is old.", knowers=[("innkeeper", "told")])
    res = cut_after(eng, 4)
    before = _state_of(eng)
    old = res.utterances[0]
    with pytest.raises(ProviderError):
        (eng.model_error if correct == "model_error" else eng.challenge_line)(old.id, "no")
    after = _state_of(eng)
    after[3].remove("correction")  # the player's note is kept
    assert after == before
    back = eng.log.last_npc_utterance()
    assert back.payload["restored"] and back.payload["replaces"] == old.id
    assert back.payload["interrupted"]


def test_a_failed_narration_rewrite_keeps_what_the_old_narration_recorded():
    eng, _ = make_engine({"narrator": ["N.", ProviderError("down")],
                          "extractor": [diff(fact("A rat ran by", "narration"))]})
    eng.turn("hello", speakers=[])
    before = _state_of(eng)
    with pytest.raises(ProviderError):
        eng.model_error(eng.last_world_output().id, "no rat")
    after = _state_of(eng)
    after[3].remove("correction")
    assert after == before


# -- a rewritten narration takes back the people the old one brought in --------------------------
@pytest.mark.parametrize("who", ["canon", "passer_by"])
def test_model_error_on_a_narration_removes_who_it_brought_in(who):
    import test_scene_cast as sc

    text, mention = (("Біля стійки сидить Ґеральт.", "Ґеральт") if who == "canon" else
                     ("Увійшов худий хлопчик-посильний.", "худий хлопчик-посильний"))
    eng, *_ = sc.make([text, "Тихо."], [mention],
                      extractor_tail=["none", diff(), "none", diff()])
    eng.scene.outside = ("myrra",)
    before = set(eng.profiles)
    eng.turn("*Озираюсь.*")
    assert len(eng.scene.present) == 3
    eng.model_error(eng.last_world_output().id, "nobody came in")
    assert eng.scene.present == (PLAYER, "horst") and eng.scene.outside == ("myrra",)
    assert not eng.log.active([SCENE_ENTRY])
    if who == "passer_by":
        assert set(eng.profiles) == before


def test_a_failed_narration_rewrite_keeps_who_was_brought_in():
    import test_scene_cast as sc

    eng, prov, *_ = sc.make(["Увійшов худий хлопчик-посильний.", ProviderError("down")],
                            ["худий хлопчик-посильний"])
    eng.turn("*Озираюсь.*")
    present, profiles = eng.scene.present, set(eng.profiles)
    with pytest.raises(ProviderError):
        eng.model_error(eng.last_world_output().id, "no")
    assert eng.scene.present == present and set(eng.profiles) == profiles
    assert [e.payload["character"] for e in eng.log.active([SCENE_ENTRY])] == [present[-1]]
    prov.script["narrator"] = ["Тихо."]
    prov.script["extractor"] = ["none", diff()]
    eng.model_error(eng.last_world_output().id, "no")  # and a later one still takes them back
    assert eng.scene.present == (PLAYER, "horst")


# -- an old line is not rewound (decisions: "Interruption and errors") --------------------------
def _then_something_happened():
    eng, _ = make_engine(_script(lines=(LINE, "Again."), extractor=[diff()] * 4),
                         judge=FakeJudge({"knowledge_channel": "none"}))
    eng.facts.add_canon("The inn is old.", knowers=[("innkeeper", "told")])
    line = eng.turn("hello", speakers=["innkeeper"]).utterances[0]
    eng.turn("*I wait.*", speakers=[])  # the player moved on and the world told more
    return eng, line


def test_the_retroactive_window_closes_with_the_next_turn():
    eng, line = _then_something_happened()
    with pytest.raises(InterruptionError):
        eng.interrupt_retroactive(2)
    assert eng.log.is_active(line.id)


def test_a_challenge_after_the_next_turn_notes_the_error_without_rewinding():
    eng, line = _then_something_happened()
    out = eng.challenge_line(line.id, "no")
    assert out.verdict == "no_channel" and not out.regenerated
    assert eng.log.is_active(line.id)


# -- closing does not lose the turn's records --------------------------------------------------
def test_close_applies_a_pending_slow_lane(tmp_path):
    prov = FakeProvider(script={"narrator": [narr("N.")], "npc": ["Aye."],
                                "extractor": [diff(fact("The well is dry", "innkeeper"))]})
    eng = Engine.create_campaign("c", prov, PROFILES, Scene("Inn", (PLAYER, "innkeeper"), time=0),
                                 root=tmp_path, narration="json", record_language=None)
    eng.turn("hello", speakers=["innkeeper"], defer_slow=True)
    eng.close()
    again = Engine.open_campaign("c", FakeProvider(), root=tmp_path)
    assert "The well is dry" in [f.content for f in again.facts.visible_to("innkeeper", 10**6)]
    again.close()


def test_a_split_action_with_a_closing_full_stop_is_not_speech():
    assert [p.kind for p in split_input("*I sit down*.")] == ["action"]
    assert [p.text for p in split_input("*I look at him* ?")] == ["I look at him", "?"]


# -- the session's line statistics follow the log ---------------------------------------------
def test_removed_lines_leave_the_session_lines():
    eng, _ = make_engine(_script(lines=("One two three.", "Four.", "Five six."),
                                 extractor=[diff(), diff(), "broken", "broken"]))
    res = eng.turn("hello", speakers=["innkeeper"])
    eng.model_error(res.utterances[0].id, "no")
    assert eng.session_lines == ["Four."]
    with pytest.raises(ExtractionRejected):
        eng.turn("again", speakers=["innkeeper"])
    assert eng.session_lines == ["Four."]


# -- a dead character's campaign is read-only --------------------------------------------------
def test_nothing_is_rewritten_after_the_character_dies():
    eng, _ = make_engine(_script(lines=(LINE, "Again."), extractor=[diff()] * 2),
                         judge=FakeJudge({"knowledge_channel": "none"}))
    eng.facts.add_canon("The inn is old.", knowers=[("innkeeper", "told")])
    line = eng.turn("hello", speakers=["innkeeper"]).utterances[0]
    eng._event(CHARACTER_DEATH, [PLAYER], {"text": "The player character dies."})
    before = [e.id for e in eng.log.active()]
    out = eng.challenge_line(line.id, "no")
    assert out.verdict == "no_channel" and not out.regenerated
    with pytest.raises(CampaignEnded):
        eng.model_error(line.id, "no")
    with pytest.raises(CampaignEnded):
        eng.interrupt_retroactive(2)
    assert [e.id for e in eng.log.active()] == before


# -- the last-resort narration is guarded like any draft ---------------------------------------
def test_last_resort_narration_still_does_not_act_for_the_player():
    bad = "Ти кладеш монету на стіл. Дощ стукає. — Геть, — кажуть звідти."
    eng, _ = make_engine({"narrator": [bad] * 3, "extractor": [diff()]},
                         judge=FakeJudge({"player_act": True}))
    res = eng.turn("hello", speakers=[])
    assert "кладеш" not in res.narration and "Дощ стукає." in res.narration


# -- nothing is judged against a dead character ------------------------------------------------
def _killers(died_already):
    from harness.judge import default_fake_judge

    judge = default_fake_judge()
    yes = lambda q, s: True  # noqa: E731
    def verdict(q, state):  # the player's own attempt fails; acts against them succeed
        return "works" if any(str(x).startswith("The act (") for x in state) else "fails"

    judge.rules.update({"outcome_attempt": died_already, "character_death": yes,
                        "npc_act_against_player": yes, "outcome_verdict": verdict})
    return judge


@pytest.mark.parametrize("died_already", [False, True])
def test_after_the_character_dies_no_further_act_is_resolved(died_already):
    eng, _ = make_engine({"narrator": [narr("N.", ["A man stabs.", "A woman stabs."]),
                                       "He falls.", "He falls again.", "And again."],
                          "extractor": [diff()]},
                         judge=_killers(died_already), outcomes=True)
    eng.turn("I jump", speakers=[])
    assert len(eng.log.active([CHARACTER_DEATH])) == 1
    assert len(eng.log.active([OUTCOME])) == 1


def test_an_act_by_nobody_in_particular_is_recorded_without_a_stray_colon():
    eng, _ = make_engine({"narrator": [narr("N.", ["A man stabs."]), "He falls."],
                          "extractor": [diff()]}, judge=_killers(False), outcomes=True)
    eng.turn("I jump", speakers=[])
    assert eng.log.active([OUTCOME])[0].payload["text"] == "A man stabs."


def test_a_failed_earlier_turn_is_not_reported_as_the_next_turns_failure():
    """A deferred turn that failed was settled and undone; the next turn stands and must not be
    told it failed (in a world that would also give its trip and its clock back)."""
    eng, _ = make_engine({"narrator": [narr("N."), narr("N.")], "npc": ["Aye.", "Aye."],
                          "extractor": [ProviderError("boom"), diff()]})
    eng.turn("first", defer_slow=True)
    eng.settle()
    assert eng.slow_failure is not None
    eng.turn("second")  # raised the first turn's error before
    assert eng.slow_failure is None
    assert [e.payload["text"] for e in eng.log.active([UTTERANCE])
            if e.payload["speaker"] == PLAYER] == ["second"]
