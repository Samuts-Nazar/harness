"""Epistemic isolation guards: what a character, the narrator, or "how does he know that?" may see."""
import pytest

from harness.judge import FakeJudge
from harness.models import CORRECTION, PLAYER
from harness.state import StateChange
from conftest import diff, narr
from test_challenge import pick, play
from test_names import make, narr_prompts, npc_prompts

LATE = "Під млином, кажуть, лежить підвал, повний кісток."


def test_a_fact_the_challenged_line_itself_produced_does_not_explain_it():
    eng, _, line = play(FakeJudge({"knowledge_channel": pick("talks about the cellar")}))
    out = eng.challenge_line(line.id, "про підвал їй ніхто не казав")
    assert out.verdict == "no_channel"


def test_the_challenged_line_is_not_its_own_channel():
    eng, _, line = play(FakeJudge({"knowledge_channel": pick("said: Під млином")}))
    out = eng.challenge_line(line.id, "про підвал їй ніхто не казав")
    assert out.verdict == "no_channel"


def test_words_said_out_of_the_speakers_hearing_are_not_a_channel():
    script = {"narrator": [narr("N.")] * 2, "npc": ["Гм.", LATE, "Не знаю."],
              "extractor": [diff()] * 5}
    eng, _ = make(script, judge=FakeJudge({"knowledge_channel": pick("скарб у колодязі")}))
    eng.scene.present = (PLAYER, "horst")
    eng.turn("Горсте, скарб у колодязі.", speakers=["horst"])
    eng.scene.present = (PLAYER, "horst", "elza")
    line = eng.turn("Що з млином?", speakers=["elza"]).utterances[0]
    assert eng.challenge_line(line.id, "про скарб вона не чула").verdict == "no_channel"


def test_a_name_learned_after_the_line_does_not_explain_it():
    script = {"narrator": [narr("N.")] * 2, "npc": [LATE, "Добре.", "Не знаю."],
              "extractor": [diff()] * 5}
    eng, _ = make(script, judge=FakeJudge({"knowledge_channel": pick("is called Рагнар")}))
    line = eng.turn("Що з млином?", speakers=["elza"]).utterances[0]
    eng.turn("Я Рагнар.", speakers=["elza"])
    assert eng.names.knows("elza", PLAYER)
    assert eng.challenge_line(line.id, "не могла знати").verdict == "no_channel"
    assert eng.log.active([CORRECTION])


@pytest.mark.parametrize("narration", ["prose", "json"])
def test_the_narrator_is_not_told_a_name_from_the_campaign_wishes(narration):
    """The player's wishes for the campaign may name people he has not met: the narrator, who
    speaks from his perception, gets the description instead."""
    reply = "N." if narration == "prose" else narr("N.")
    eng, prov = make({"narrator": [reply], "npc": ["Гм."], "extractor": [diff(), diff()]},
                     narration=narration)
    eng.ctx.intent = "Горст має бути сварливим."
    eng.turn("Дивлюся навколо.", speakers=["elza"])
    prompt = narr_prompts(prov)[0]
    assert "Горст" not in prompt and "кремезний сивий чоловік" in prompt


def test_an_npc_is_not_shown_what_others_carry_hidden():
    eng, prov = make({"narrator": [narr("N.")], "npc": ["Гм."], "extractor": [diff()]})
    eng.apply_state_change(StateChange(PLAYER, "inventory", "add", "отруєний стилет", False))
    eng.apply_state_change(StateChange("horst", "inventory", "add", "крадений перстень", False))
    eng.apply_state_change(StateChange("elza", "inventory", "add", "ключ від комори", False))
    eng.turn("Добрий вечір.", speakers=["elza"])
    prompt = npc_prompts(prov)[0]
    assert "ключ від комори" in prompt
    assert "стилет" not in prompt and "перстень" not in prompt


def _rumour(eng):
    """Elza's fact that Horst and then the player hear later, through events."""
    fid = eng.facts.add_canon("Міст на півдні згорів.", knowers=[("elza", "told")])
    ev = eng.log.append("scripted", game_time=eng.scene.time, location="Inn", payload={})
    for who in ("horst", PLAYER):
        eng.facts.add_knower(fid, who, "heard", learned_at=eng.scene.time, event_id=ev.id)
    return fid, ev


def test_rolling_back_how_someone_learned_a_fact_takes_the_knowledge_away():
    eng, prov = make({"narrator": [narr("N.")], "npc": ["Гм."], "extractor": [diff()]})
    fid, ev = _rumour(eng)
    assert [f.id for f in eng.facts.visible_to("horst", eng.scene.time)] == [fid]
    eng.rollback(ev.id)
    assert eng.facts.visible_to("horst", eng.scene.time) == []
    # the fact itself stays, and nobody who only "heard" it is listed any more
    assert [k.character for k in eng.facts.get(fid).knowers] == ["elza"]
    eng.turn("Що нового?", speakers=["horst"])
    assert "Міст" not in npc_prompts(prov)[0]


def test_a_rolled_back_rumour_leaves_the_narrators_view():
    """A campaign fact that only others know is not the narrator's to tell, also after the
    player's own way of knowing it was rolled back."""
    eng, prov = make({"narrator": [narr("N.")], "npc": ["Гм."], "extractor": [diff()]})
    src = eng.log.append("scripted", game_time=0, location="Inn", payload={})
    fid = eng.facts.add_campaign("Міст на півдні згорів.", source_event_id=src.id, game_time=0,
                                 location="Inn", notability=0.5, knowers=[("elza", "told")])
    ev = eng.log.append("scripted", game_time=0, location="Inn", payload={})
    eng.facts.add_knower(fid, PLAYER, "heard", learned_at=0, event_id=ev.id)
    eng.rollback(ev.id)
    eng.turn("Що нового?", speakers=["horst"])
    assert "Міст" not in narr_prompts(prov)[0]
