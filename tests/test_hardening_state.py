"""Hardening: state, knowledge and the world (epistemic isolation, rollback, parsing)."""
import json

import pytest

from conftest import diff, make_engine
from harness.judge import FakeJudge
from harness.models import PLAYER
from harness.state import StateChange


def text_of(messages):
    return "\n".join(m["content"] for m in messages)


def test_narrator_does_not_see_what_others_hide():
    eng, _ = make_engine({})
    eng.apply_state_change(StateChange("bard", "inventory", "add", "poisoned dagger", observable=False))
    eng.apply_state_change(StateChange("bard", "clothing", "add", "red doublet"))
    eng.apply_state_change(StateChange("bard", "internal", "add", "sleeping curse",
                                       channel="magic", aware=False))
    eng.apply_state_change(StateChange(PLAYER, "inventory", "add", "lucky coin", observable=False))
    prompt = text_of(eng.ctx.narrator(eng.scene, "I look around."))
    assert "red doublet" in prompt and "lucky coin" in prompt  # seen, and his own
    assert "poisoned dagger" not in prompt
    assert "sleeping curse" not in prompt


# -- judge parsing ---------------------------------------------------------------------------------
from harness.judge import (DecisionJudge, JudgeError, LLMJudge, choice_q,  # noqa: E402
                           score_q, yes_no_q)
from harness.providers import FakeProvider  # noqa: E402


def llm(*replies):
    return LLMJudge(FakeProvider(script={"j": list(replies)}), "j")


def one(judge, q):
    return judge.ask(["s"], {"q": q})["q"]


@pytest.mark.parametrize("answer", [True, "true", "Yes", "так"])
def test_llm_judge_reads_every_spelling_of_yes(answer):
    j = llm(*[json.dumps({"q": {"answer": answer}})] * 2)
    assert one(j, yes_no_q("?")).answer is True


@pytest.mark.parametrize("answer", ["maybe", "", None, 1.5])
def test_llm_judge_does_not_take_a_non_answer_as_no(answer):
    good = json.dumps({"q": {"answer": "yes"}})
    j = llm(json.dumps({"q": {"answer": answer}}), good)
    assert one(j, yes_no_q("?")).answer is True  # asked again


@pytest.mark.parametrize("p", [95, -3, float("nan")])
def test_llm_judge_keeps_probabilities_in_range(p):
    for answer in ("yes", "no"):
        got = one(llm(json.dumps({"q": {"answer": answer, "p_yes": p}})), yes_no_q("?"))
        assert 0.0 <= got.probability <= 1.0
        assert all(0.0 <= v <= 1.0 for v in got.probabilities.values())


def test_llm_judge_rejects_a_score_that_is_not_a_number():
    bad = json.dumps({"q": {"answer": float("nan")}})
    j = llm(bad, json.dumps({"q": {"answer": 2}}))
    assert one(j, score_q("?", legend=("a", "b", "c"))).answer == 2


def _hosted(answers):
    import httpx

    def reply(request):
        return httpx.Response(200, json={"answers": answers, "usage": {}})

    from harness.policy import DEFAULT_JUDGE_FIRST
    return DecisionJudge("k", DEFAULT_JUDGE_FIRST,
                         client=httpx.Client(transport=httpx.MockTransport(reply)))


@pytest.mark.parametrize("answers,question", [
    ({"q": {"choice": "banana"}}, choice_q("?", ["a", "b"])),
    ({"q": ["a"]}, choice_q("?", ["a", "b"])),
    (["a"], choice_q("?", ["a", "b"])),
    ({"q": {"noul": 7}}, yes_no_q("?")),
    ({"q": {"choice": "a", "probabilities": ["a"]}}, choice_q("?", ["a", "b"])),
])
def test_hosted_judge_raises_judge_error_on_a_malformed_answer(answers, question):
    with pytest.raises(JudgeError):
        one(_hosted(answers), question)


# -- knowledge and rollback ------------------------------------------------------------------------
def test_knowledge_rolled_back_can_be_learned_again():
    eng, _ = make_engine({})
    fid = eng.facts.add_canon("The mill burned.")

    def hears():
        ev = eng._event("heard", ["bard"], {})
        eng.facts.add_knower(fid, "bard", "heard", learned_at=0, event_id=ev.id)
        return ev

    eng.log.rollback(hears().id)
    assert eng.facts.visible_to("bard", 0) == []
    hears()
    assert [f.id for f in eng.facts.visible_to("bard", 0)] == [fid]


# -- "how does he know that?" ----------------------------------------------------------------------
from harness import knowledge  # noqa: E402


def test_what_a_character_is_unaware_of_is_no_channel_of_theirs():
    eng, _ = make_engine({})
    eng.apply_state_change(StateChange("bard", "internal", "add", "sleeping curse", aware=False))
    eng.apply_state_change(StateChange("bard", "clothing", "add", "red doublet"))
    channels = " ".join(i.text for i in knowledge.items_for(eng, "bard"))
    assert "red doublet" in channels and "sleeping curse" not in channels
    assert "sleeping curse" in json.dumps(eng.knowledge_report("bard"))  # the debug view keeps it



def test_an_old_line_still_has_what_was_heard_before_it():
    eng, _ = make_engine({})
    eng._utterance("bard", "The bridge is down.")
    line = eng._utterance("innkeeper", "So the bridge is down.")
    for i in range(eng.ctx.history_limit + 2):
        eng._utterance("bard", f"La la {i}.")
    heard = [i.text for i in knowledge.items_for(eng, "innkeeper", before=line.id)
             if i.kind == knowledge.SEEN]
    assert any("The bridge is down." in t for t in heard)


# -- names are masked in every form ----------------------------------------------------------------
from harness.eventlog import EventLog  # noqa: E402
from harness.db import connect  # noqa: E402
from harness.models import CharacterProfile  # noqa: E402
from harness.names import Names  # noqa: E402


def names_of(name):
    return Names(EventLog(connect()), {"x": CharacterProfile("x", name, appearance="незнайомка")})


@pytest.mark.parametrize("written", ["Мар'яна", "Мар’яна", "Марʼяна", "МАР’ЯНИ", "Мар‘яну"])
def test_every_apostrophe_masks_the_name(written):
    for name in ("Мар'яна", "Мар’яна"):
        n = names_of(name)
        assert n.mask("player", f"Тут була {written}.") == "Тут була незнайомка."


@pytest.mark.parametrize("name,form", [
    ("Вернон Роше", "Вернона Роше"),
    ("Філіппа Ейльгарт", "Філіппи Ейльгарт"),
    ("Сержант Ґрім", "Сержанта Ґріма"),
    ("Василь", "Василя"), ("Василь", "Василеві"), ("Василь", "Василю"), ("Василь", "Василь"),
    ("Андрій", "Андрія"), ("Андрій", "Андрієві"), ("Андрій", "Андрій"),
    ("Марко", "Марка"), ("Марко", "Маркові"), ("Марко", "Марко"),
    ("Зоська", "Зосьці"), ("Ольга", "Ользі"), ("Далька", "Дальці"),
    ("Марія", "Марією"),
])
def test_a_declined_name_is_masked(name, form):
    n = names_of(name)
    assert n.mask("player", f"Я бачив {form}!") == "Я бачив незнайомка!"
    assert n.unknown_mentioned("player", form) == ["x"]


@pytest.mark.parametrize("name,word", [("Марко", "Марки"[:4] + "ет"), ("Василь", "Василиск"),
                                       ("Вернон Роше", "Вернон"), ("Адда", "Аддити")])
def test_a_longer_word_is_not_a_name(name, word):
    assert names_of(name).mask("player", word) == word


def test_the_name_list_of_a_prompt_offers_no_unlearned_name():
    from harness.glossary import Entry, Glossary
    from harness.models import Scene
    from harness.pipeline import Engine, ModelConfig

    profiles = [CharacterProfile(PLAYER, "Ґеральт"),
                CharacterProfile("marta", "Марта", appearance="жінка в хустці")]
    g = Glossary([Entry("Марта", stem="Март")])
    eng = Engine(FakeProvider(script={}), profiles, Scene("Inn", (PLAYER, "marta")),
                 models=ModelConfig(), glossary=g)
    msgs = eng.ctx.finish([{"role": "system", "content": "s"},
                           {"role": "user", "content": "Мартовський сніг, смарт."}], PLAYER)
    assert "Марта" not in text_of(msgs)


# -- extractor diff --------------------------------------------------------------------------------
from harness.extractor import validate_diff  # noqa: E402
from harness.state import apply  # noqa: E402


def test_a_dropped_move_does_not_leave_the_container_open():
    state: dict = {}
    apply(state, StateChange("bard", "inventory", "add", "bag", id="item:bag"))
    apply(state, StateChange("bard", "inventory", "add", "ring", id="item:ring",
                             location="in:item:bag"))
    move = {"character": "bard", "category": "inventory", "op": "move", "item": "ring",
            "source": "narration", "location": "in:item:nowhere"}
    diff = validate_diff({"state_changes": [move]}, present=["bard"], sources={"narration"},
                         state=state)
    assert diff.changes == [] and len(diff.dropped) == 1


def test_an_item_is_not_resolved_by_a_part_of_a_word():
    from harness import items

    state: dict = {}
    apply(state, StateChange("bard", "inventory", "add", "monkey figurine", id="item:monkey-figurine"))
    assert items.resolve("key", "bard", state) is None
    assert items.resolve("monkey", "bard", state) == "item:monkey-figurine"
    apply(state, StateChange("bard", "inventory", "add", "key", id="item:key"))
    assert items.resolve("monkey box", "bard", state) is None


# -- reading ----------------------------------------------------------------------------
@pytest.mark.parametrize("term", ["сім'я", "сім’я", "пам'ять"])
def test_a_search_finds_words_with_any_apostrophe(term):
    from harness.readable import grep_lines

    lines = ["Його сім’я і пам’ять.", "Інше."]
    assert grep_lines(lines, [term], context_lines=0)
    assert grep_lines([x.replace("’", "'") for x in lines], [term], context_lines=0)


def test_the_narrator_does_not_hear_of_a_death_far_away():
    from harness.npcgen import Vitals

    eng, _ = make_engine({}, present=(PLAYER, "bard"))
    eng.vitals.register(Vitals("innkeeper", "northern", "m", -70 * 360 * 1440, 10))
    eng.scene.time = 20
    assert eng.process_natural_deaths()
    assert "died of natural causes" not in text_of(eng.ctx.narrator(eng.scene, "I wait."))


def test_a_far_canon_event_with_no_people_is_not_the_narrators_scenery():
    from test_world import build
    from harness.world.canon_adapter import ListCanon, ScheduledEvent

    t = 20 * 60 + 30
    canon = ListCanon([
        ScheduledEvent("far", t, "palace", (), "The palace roof fell in", (), 0.3),
        ScheduledEvent("near", t, "tavern", (), "A shutter bangs in the wind", (), 0.3)])
    eng, w, _ = build(canon=canon)
    w.tick(t + 10)
    prompt = text_of(eng.ctx.narrator(eng.scene, "I wait."))
    assert "shutter bangs" in prompt
    assert "palace roof" not in prompt


# -- a corrected line and what its speaker had just noticed ----------------------------------------
def test_a_replaced_line_still_answers_what_the_speaker_noticed():
    eng, prov = make_engine({"npc": ["Що за меч?", "Прибери меч.", "Гм."],
                             "narrator": ["N."], "extractor": [diff()] * 4},
                            judge=FakeJudge({"salience": True, "knowledge_channel": "none"}))
    eng.apply_state_change(StateChange(PLAYER, "equipment", "add", "drawn sword"))
    res = eng.turn("Привіт.", speakers=["bard"])
    eng.challenge_line(res.utterances[0].id, "не міг знати")
    prompts = [text_of(m) for _, m in prov.calls if "Dandelion" in m[0]["content"]]
    assert "just noticed" in prompts[-1] and "drawn sword" in prompts[-1]
    assert eng.notices.pending("bard") == []  # surfaced by the line that stands


def test_a_huge_number_is_a_rejected_diff_not_a_crash():
    from harness.extractor import DiffValidationError

    fact = {"content": "x", "source": "narration", "notability": 10 ** 400}
    with pytest.raises(DiffValidationError):
        validate_diff({"new_facts": [fact]}, present=[], sources={"narration"})
