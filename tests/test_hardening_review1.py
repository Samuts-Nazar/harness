"""Bugs found by the independent review of the hardening round (reports/hardening/review1.md).
Fakes only."""
import pytest

from harness.db import connect
from harness.eventlog import EventLog
from harness.models import ACTION as ACTION_EVENT, PLAYER, UTTERANCE, CharacterProfile
from harness.names import Names
from harness.providers import ProviderError
from harness.state import StateChange
from harness.streaming import InterruptHandle
from conftest import change, diff, fact, make_engine, narr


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


# -- what a narration showed goes with it ---------------------------------------------------------
def test_a_rewritten_narration_takes_its_observable_actions_with_it():
    drawn = "The bard draws a sword."
    d = diff(fact("The bard drew a sword", "action1"),
             changes=(change("bard", "equipment", "add", "a drawn sword", "action1"),))
    eng, _ = make_engine({"narrator": [narr(drawn, actions=[drawn]),
                                       narr("The bard sits.", actions=["The bard sits down."])],
                          "extractor": [d, diff(fact("The bard sat down", "action1"))]})
    eng.turn("hello", speakers=[])
    assert eng.live.snapshot()["bard"]
    eng.model_error(eng.last_world_output().id, "the bard has no sword")
    assert not eng.live.snapshot().get("bard")
    assert [e.payload["text"] for e in eng.log.active([ACTION_EVENT])] == ["The bard sits down."]
    assert [f.content for f in eng.facts.visible_to("innkeeper", 10**6)] == ["The bard sat down"]


def test_a_failed_narration_rewrite_puts_its_observable_actions_back():
    drawn = "The bard draws a sword."
    eng, _ = make_engine({"narrator": [narr(drawn, actions=[drawn]), ProviderError("down")],
                          "extractor": [diff(fact("The bard drew a sword", "action1"))]})
    eng.turn("hello", speakers=[])
    with pytest.raises(ProviderError):
        eng.model_error(eng.last_world_output().id, "no")
    acts = eng.log.active([ACTION_EVENT])
    assert [e.payload["text"] for e in acts] == [drawn]
    assert acts[0].cause_id == eng.last_world_output().id
    assert [f.content for f in eng.facts.visible_to("innkeeper", 10**6)] == ["The bard drew a sword"]


# -- a correction that failed: the news of the restored output is the same news -------------------
def test_a_failed_correction_does_not_make_the_same_news_twice():
    import test_world as tw
    from harness.world import news as nw

    eng, w, prov = tw.build({"authority_reaction": tw.R_PATROL, "authority_escalate": False})
    ev = eng._event("narration", [], {"text": "The roof of the tavern falls in."}, witnesses=[])
    fid = eng.facts.add_campaign(
        "The tavern roof fell in", source_event_id=ev.id, game_time=eng.scene.time,
        location=eng.scene.location, notability=0.9,
        knowers=[(PLAYER, "witnessed"), ("innkeeper", "witnessed")])
    w.register_news([fid])
    w.tick(eng.scene.time + 180)

    def count():
        return {t: len(eng.log.active([t])) for t in (
            nw.WORLD_NEWS, nw.NEWS_VERSION, nw.WORLD_REACTION, nw.WORLD_ARRIVAL)}
    before = count()
    assert before[nw.NEWS_VERSION] and before[nw.WORLD_REACTION]
    prov.script["narrator"] = [ProviderError("down")]
    with pytest.raises(ProviderError):
        eng.model_error(ev.id, "no")
    assert count() == before
    w.resolve(eng.scene.time, kinds=("authority",))
    assert count() == before, "the guard heard of it and marched out a second time"


# -- a cut between "ready to speak" and the first word ---------------------------------------------
def test_a_cut_as_the_line_begins_writes_no_empty_line():
    class Late(InterruptHandle):
        asked = 0

        @property
        def requested(self):  # fires right after the first look at it
            self.asked += 1
            return self.asked > 1

    eng, _ = make_engine({"narrator": [narr("N.")], "npc": ["Never heard words.", "Second."],
                          "extractor": [diff()]})
    h = Late()
    res = eng.turn("hello", speakers=["innkeeper", "bard"], handle=h)
    said = [e.payload["text"] for e in eng.log.active([UTTERANCE])]
    assert "" not in said and res.interrupted


# -- a campaign made before records named the player character -----------------------------------
def test_an_item_an_old_record_calls_the_players_can_still_be_removed():
    eng, _ = make_engine({"narrator": [narr("N.")], "extractor": [diff(changes=(
        change("bard", "equipment", "remove", "the player's knife", "player"),))]})
    eng.apply_state_change(StateChange("bard", "equipment", "add", "the player's knife", True))
    eng.turn("I take my knife back.", speakers=[])
    assert not eng.live.snapshot().get("bard")


# -- the dead stay dead ----------------------------------------------------------------------------
def _old_man(eng):
    spec = eng.fresh_npc(2, "northern", age=70)
    eng.add_npc(spec)
    return spec, eng.vitals.people[spec.id].death_t + 1


def test_a_dead_person_does_nothing_off_screen():
    import test_world as tw
    eng, w, _ = tw.build({})
    man, later = _old_man(eng)
    w.cast[man.id] = w.here()
    eng.agents.promote(man.id, eng.scene)
    assert man.id in w._eligible(later) and w.where(man.id) == w.here()
    assert eng.process_natural_deaths(later)
    assert man.id not in w._eligible(later)
    assert man.id not in eng.agents.agents()  # the plain off-screen updater
    assert w.where(man.id) is None


def test_a_dead_person_is_not_let_back_into_the_scene():
    import test_scene_cast as sc
    eng, prov, judge, _ = sc.make([], [])
    man, later = _old_man(eng)
    eng.scene_cast.source = None  # an invented person: no canon calendar
    judge.rules["cast_plausible"] = True
    eng.scene.time = later
    assert eng.process_natural_deaths()
    prov.script["narrator"] = [f"Біля стійки стоїть {man.name}.", "Дощ стукає у вікна."]
    prov.script["extractor"] = [man.name, "none", "none", diff()]
    res = eng.turn("*Озираюсь.*")
    assert man.id not in eng.scene.present
    assert res.narration == "Дощ стукає у вікна."
    second = [str(m) for mod, m in prov.calls if mod == "narrator"][1]
    assert f"{man.name} is not here" in second  # not "is dead": the player was not there for it
