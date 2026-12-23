"""Narration the player cut off was never said ("said" means delivered): the engine records and
uses only the delivered words, and nobody the unseen part brought in enters. Fakes only."""
import pytest

from harness import assistant
from harness.director import EXCHANGE_HEADER, PLAYER_FLOOR
from harness.judge import FakeJudge
from harness.models import ACTION, NARRATION, PLAYER, SCENE_ENTRY, UTTERANCE, CharacterProfile, Scene
from harness.outcome import OUTCOME, chronicle
from harness.pipeline import Engine, ModelConfig
from harness.scene_cast import SceneCast
from harness.streaming import InterruptHandle
from conftest import diff, fact

SEEN = "Корчма гуде, дим стелиться під стелею."  # 6 words
TEXT = (SEEN + " Горст протирає кухоль.\n\nНа порозі стає висока жінка в червоному плащі. "
        "Горст ховає під стійку закривавлений ніж.")
HIDDEN = ("плащ", "ніж", "жінка в черв")
LOOK = "висока жінка в червоному плащі"
PROFILES = [
    CharacterProfile(PLAYER, "Рагнар", "Мандрівник.", appearance="незнайомець із мечем"),
    CharacterProfile("horst", "Горст", "Староста.", appearance="кремезний сивий чоловік"),
]


class Models:
    """Answers by what the prompt really holds, so whatever reaches a prompt shows."""

    def __init__(self, parallel, narrations=(TEXT,)):
        self.parallel_ok, self.narrations = parallel, list(narrations)
        self.calls = []

    def complete(self, model, messages):
        body = "\n".join(m["content"] for m in messages)
        self.calls.append((model, body))
        if model == "narrator":
            return self.narrations.pop(0) if len(self.narrations) > 1 else self.narrations[0]
        if model == "npc":
            return "Бачу." if any(h in body for h in HIDDEN) else "Чого тобі?"
        if "observable actions" in body:
            return "Горст ховає ніж." if "ніж" in body else "none"
        if "List every OTHER person" in body:
            return LOOK if LOOK in body else "none"
        if "fact extractor" in body:
            return diff(fact("Горст ховає ніж.", "narration")) if "ніж" in body else diff()
        return ""

    def of(self, model):
        return [b for m, b in self.calls if m == model]


def on_text(yes):
    """The judge of who the seen part shows: decided by the text it is given."""
    return lambda q, state: yes in "\n".join(state)


def engine(parallel, *, dialogue="living", narrations=(TEXT,), rules=None, **kw):
    def nxt(q, state):  # Horst answers once per turn
        return PLAYER_FLOOR if any(str(x).startswith(EXCHANGE_HEADER) for x in state) else "horst"

    prov = Models(parallel, narrations)
    judge = FakeJudge({"director_narration": True, "director_next": nxt, "director_shape": "short",
                       "director_first": "horst", "cast_seen": on_text(LOOK), **(rules or {})})
    eng = Engine(prov, PROFILES, Scene("Корчма", (PLAYER, "horst"), time=0), models=ModelConfig(),
                 judge=judge, narration="prose", record_language=None, dialogue=dialogue, **kw)
    eng.acquaint(PLAYER, "horst")
    return eng, prov, judge


def leaks(text):
    return [h for h in HIDDEN if h in text]


BOTH = pytest.mark.parametrize("parallel", [False, True], ids=["sequential", "parallel"])
DIALOGUE = pytest.mark.parametrize("dialogue", ["living", "classic"])


@BOTH
@DIALOGUE
@pytest.mark.parametrize("defer", [False, True], ids=["settled", "deferred"])
@pytest.mark.parametrize("words", [0, 5, 6, 13])
def test_only_the_delivered_narration_is_recorded_and_used(parallel, dialogue, defer, words,
                                                           tmp_path):
    """13 words: cut in the middle of the sentence that brings the woman in."""
    eng, prov, judge = engine(parallel, dialogue=dialogue, campaign_dir=tmp_path)
    mark = {}

    def shown(text):
        assert text == TEXT
        mark["calls"], mark["asked"] = len(prov.calls), len(judge.asked)
        return words

    res = eng.turn("*Озираюсь.*", on_narration=shown, defer_slow=defer)
    eng.settle()
    assert eng.slow_failure is None
    kept = [e.payload["text"] for e in eng.log.active([NARRATION])]
    assert [t.split() for t in kept] == ([TEXT.split()[:words]] if words else [])
    assert [u.payload["text"] for u in res.utterances] == ["Чого тобі?"], "the scene goes on"
    assert not leaks(res.narration) and not leaks(str(eng.reports[-1]))
    for e in eng.log.active():
        assert not leaks(str(e.payload)), e
    assert not [f for c in ("horst", PLAYER) for f in eng.facts.visible_to(c, 10**6)
                if leaks(f.content)]
    assert not leaks(str(chronicle(eng)))
    assert not leaks(str(assistant.context(eng)))
    assert not leaks("\n".join(p.read_text(encoding="utf-8") for p in tmp_path.rglob("*")
                               if p.is_file()))
    eng.turn("Що нового?", on_narration=lambda t: 0)
    # the next turn's narration (the same text) is cut before its first word
    later = [b for m, b in prov.calls[mark["calls"]:]
             if not ("observable actions" in b or m == "npc")]
    assert not [b for b in later if leaks(b) and "List every OTHER" not in b]
    said = [e.payload["text"] for e in eng.log.active([UTTERANCE])
            if e.payload["speaker"] == "horst"]
    assert said == ["Чого тобі?"] * 2, "Horst never heard of it"


@BOTH
@pytest.mark.parametrize("words,here", [(0, False), (6, False), (13, False), (18, True)])
def test_who_only_the_unseen_part_brought_in_is_not_here(parallel, words, here):
    eng, _, _ = engine(parallel)
    eng.scene_cast = SceneCast(None, culture="northern")
    eng.turn("*Озираюсь.*", on_narration=lambda t: words)
    came = [c for c in eng.scene.present if c not in (PLAYER, "horst")]
    assert bool(came) is here
    assert bool(eng.log.active([SCENE_ENTRY])) is here
    assert len(eng.profiles) == 2 + here
    if here:  # and a corrected narration still takes them back
        eng.model_error(eng.last_world_output().id, "Нікого не було.") if (
            eng.last_world_output().type == NARRATION) else None


def test_a_person_known_from_before_goes_back_nearby():
    eng, _, _ = engine(False, narrations=[SEEN + " Заходить Мірра."])
    eng.profiles["myrra"] = CharacterProfile("myrra", "Мірра", "Торговка.", appearance="торговка")
    eng.scene.outside = ("myrra",)
    eng.acquaint(PLAYER, "myrra")
    eng.scene_cast = SceneCast(None, culture="northern")
    real = eng.provider.complete
    eng.provider.complete = lambda m, msgs: ("Мірра" if "List every OTHER" in msgs[-1]["content"]
                                             else real(m, msgs))
    eng.turn("*Озираюсь.*", on_narration=lambda t: 6)
    assert eng.scene.present == (PLAYER, "horst") and eng.scene.outside == ("myrra",)


def test_without_a_judge_the_words_decide_who_was_seen():
    from harness.judge import JudgeError

    def down(q, state):
        raise JudgeError("down")

    for words, here in ((6, False), (18, True)):
        eng, _, _ = engine(False, rules={"cast_seen": down})
        eng.scene_cast = SceneCast(None, culture="northern")
        eng.turn("*Озираюсь.*", on_narration=lambda t: words)
        assert (len(eng.scene.present) == 3) is here


@BOTH
@DIALOGUE
def test_a_new_input_typed_over_the_narration_ends_the_turn(parallel, dialogue):
    """The player types over the narration: the words so far stay, nobody speaks any more."""
    eng, prov, _ = engine(parallel, dialogue=dialogue)
    h = InterruptHandle()

    def shown(text):
        h.request()
        return 6

    res = eng.turn("*Озираюсь.*", on_narration=shown, handle=h)
    assert res.interrupted and res.stop_reason == "interrupted" and res.utterances == []
    assert [e.payload["text"] for e in eng.log.active([NARRATION])] == [SEEN]
    assert eng.intents.pending("horst") == []


def test_the_paragraph_that_resolves_an_npcs_act_is_kept_as_far_as_it_was_seen():
    from test_hardening_turnloop import _killers

    judge = _killers(False)
    judge.rules.update({"character_death": False, "director_first": "horst"})
    prov = Models(False)
    for words in (0, 6):
        prov.narrations = ["Горст бере ніж.", SEEN + " Клинок дзвенить об підлогу."]
        eng = Engine(prov, PROFILES, Scene("Корчма", (PLAYER, "horst"), time=0),
                     models=ModelConfig(), judge=judge, narration="prose", record_language=None,
                     outcomes=True, dialogue="classic")
        eng.acquaint(PLAYER, "horst")
        res = eng.turn("Стою.", speakers=[],
                       on_narration=lambda t: words if "Клинок" in t else None)
        assert len(eng.log.active([OUTCOME])) == 1, "what the world judged stays"
        got = [e.payload["text"] for e in eng.log.active([NARRATION])]
        assert got == ["Горст бере ніж."] + ([SEEN] if words else [])
        assert "Клинок" not in res.narration
        assert "Клинок" not in prov.of("extractor")[-1]


def test_a_narration_written_for_an_empty_exchange_is_kept_as_far_as_it_was_seen():
    eng, prov, _ = engine(False, rules={"director_narration": False})
    eng._utterance("horst", "Раніше.")  # not the first turn of the scene
    real = prov.complete
    prov.complete = lambda m, msgs: "" if m == "npc" else real(m, msgs)
    eng.scene_cast = SceneCast(None, culture="northern")
    res = eng.turn("Мовчу.", on_narration=lambda t: 6)
    assert res.narration == SEEN
    assert [e.payload["text"] for e in eng.log.active([NARRATION])] == [SEEN]
    assert eng.scene.present == (PLAYER, "horst")
    assert not leaks(prov.of("extractor")[-1])


def test_a_model_error_on_a_cut_narration_and_its_failure():
    eng, prov, _ = engine(False, dialogue="classic")
    eng.turn("*Озираюсь.*", speakers=[], on_narration=lambda t: 6)
    cut = eng.last_world_output()
    real, prov.complete = prov.complete, lambda m, msgs: 1 / 0
    with pytest.raises(Exception):
        eng.model_error(cut.id, "Не так.")
    prov.complete = real
    assert [e.payload["text"] for e in eng.log.active([NARRATION])] == [SEEN]
    prov.narrations = ["Тиша."]
    assert eng.model_error(eng.last_world_output().id, "Не так.").text == "Тиша."
    assert [e.payload["text"] for e in eng.log.active([NARRATION])] == ["Тиша."]


def test_a_turn_that_fails_after_a_cut_leaves_nothing():
    eng, prov, _ = engine(False)
    eng.scene_cast = SceneCast(None, culture="northern")
    real = prov.complete
    prov.complete = lambda m, msgs: 1 / 0 if m == "npc" else real(m, msgs)
    before = len(eng.log.active())
    with pytest.raises(ZeroDivisionError):
        eng.turn("*Озираюсь.*", on_narration=lambda t: 18)
    assert len(eng.log.active()) == before and eng.scene.present == (PLAYER, "horst")


def test_a_cut_resolution_does_not_remove_who_the_first_narration_brought_in():
    from test_hardening_turnloop import _killers

    judge = _killers(False)
    judge.rules.update({"character_death": False, "cast_seen": on_text(LOOK)})
    prov = Models(False, [TEXT, SEEN + " Клинок дзвенить об підлогу."])
    eng = Engine(prov, PROFILES, Scene("Корчма", (PLAYER, "horst"), time=0), models=ModelConfig(),
                 judge=judge, narration="prose", record_language=None, outcomes=True,
                 dialogue="classic")
    eng.acquaint(PLAYER, "horst")
    eng.scene_cast = SceneCast(None, culture="northern")
    eng.turn("Стою.", speakers=[], on_narration=lambda t: 6 if "Клинок" in t else None)
    assert [e.payload["text"] for e in eng.log.active([NARRATION])][-1] == SEEN
    assert len(eng.scene.present) == 3 and eng.log.active([SCENE_ENTRY])
