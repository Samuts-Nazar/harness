"""What carries a weak model: the move decided before the line (harness/move.py), faults code can see
(harness/linecheck.py), answers held to a schema, and a reason given with every new try. Fakes only."""
import json

import pytest

from harness.evalkit import moments as M
from harness.extractor import diff_schema
from harness.judge import FakeJudge, JudgeError, LLMJudge, choice_q, yes_no_q
from harness.linecheck import claims, dashes, faults
from harness.move import (FACTS_ASKED, NO_FACT, Move, claims_nothing, decide_move, find_fact,
                          is_question, last_thing, shown_facts, unfounded)
from harness.providers import FakeProvider
from conftest import diff, make_engine, narr

KEY = "Горст gives the key only for twenty orens."


def by_text(**rules):
    """A judge that answers by words of the question: {"part of the question": option key}."""
    def rule(q, state):
        return next((a for part, a in rules.items() if part.replace("_", " ") in q.text), None)
    return FakeJudge({"npc_move": rule, "npc_fact": rules.get("fact", NO_FACT),
                      "unknown_claim": rules.get("claim", "known")})


# -- the move -------------------------------------------------------------------------------------
def test_a_question_about_a_known_thing_is_answered():
    j = by_text(fact="f1", record_about="open")
    assert decide_move(j, "Горст", "elder", [f"- {KEY}"], ["Р: Чий це ключ?"]) == Move("answer", KEY)
    assert not any("go against" in q.text for _, qs in j.asked for q in qs.values()), \
        "a bare question claims nothing, so it is not compared with the record"


@pytest.mark.parametrize("about", ["crime", "quiet"])
def test_an_own_secret_is_kept_back(about):
    j = by_text(fact="f1", record_about=about)
    assert decide_move(j, "Горст", "", [KEY], ["Р: Хто це зробив?"]).kind == "hide"


def test_without_a_record_code_knows_there_is_nothing_to_tell_or_deny():
    assert decide_move(by_text(asked_about="other"), "Горст", "", [], ["Р: Хто вкрав?"]) == Move("unknown")
    assert decide_move(by_text(asked_about="own"), "Горст", "", [], ["Р: Почім кімната?"]) == Move("answer")


def test_a_claim_against_a_record_is_denied():
    j = by_text(fact="f1", go_against="yes")
    assert decide_move(j, "Горст", "", [KEY], ["Р: Я заплатив. Давай ключ."]) == Move("object", KEY)


def test_a_request_and_talk_offer_different_moves():
    def options(j):
        return list(next(iter(j.asked[-1][1].values())).options)
    j = by_text(ask_for="do")
    decide_move(j, "Горст", "", [], ["Р: Проведи мене."])
    assert options(j) == ["refuse", "bargain", "agree"]
    j = by_text(ask_for="talk")
    decide_move(j, "Горст", "", [], ["Р: Ну й погода."])
    assert options(j) == ["remark", "press"]


def test_hearsay_counts_as_known_but_own_words_and_questions_do_not():
    j = by_text(fact="f1", record_about="open")
    m = decide_move(j, "Горст", "", [], ["Ельза: Він утік.", "Горст: Дощ.", "Р: Хто там?",
                                         "Р: Ельза щось казала про мене?"])
    assert m == Move("answer", "heard: Ельза: Він утік.")
    facts = [q for _, qs in j.asked for q in qs.values() if q.tag == "npc_fact"]
    assert list(facts[0].options.values())[:-1] == ["heard: Ельза: Він утік."]


def test_a_long_memory_is_read_in_parts_and_nothing_is_cut_off():
    lines = [f"cart {i}" for i in range(2 * FACTS_ASKED)] + ["last"]
    lines[0] = "the daughter is ill"

    def rule(q, state):
        return next((k for k, v in q.options.items() if v in ("the daughter is ill", "last")), NO_FACT)
    j = FakeJudge({"npc_fact": rule})
    assert find_fact(j, "Горст", lines, "Р: Як дочка?") == "the daughter is ill"
    assert len(j.asked) == 4, "three parts, and what they gave compared once"


def test_the_reply_is_to_the_words_not_to_the_narration_after_them():
    seen = ["Р: Що під млином?", "[you see] Горст дивиться на двері."]
    assert last_thing(seen) == ([], seen[0])
    assert last_thing(["Е: Дощ.", "[you see] Р does: стукає."])[1] == "[you see] Р does: стукає."
    assert last_thing(seen[1:])[1] == seen[1]
    j = by_text(asked_about="other")
    assert decide_move(j, "Горст", "", [], seen) == Move("unknown")


def test_question_shapes():
    assert is_question("Р: *сідаю* Чия підвода?") and not is_question("Р: Давай ключ.")
    assert claims_nothing("Р: Чия то підвода стоїть надворі?")
    assert not claims_nothing("Р: Ти ж обіцяв, забув?")
    assert not claims_nothing("Р: Я заплатив. Де ключ?")


def test_the_writer_sees_few_records_and_always_the_chosen_one():
    many = [f"- r{i}" for i in range(50)]
    got = shown_facts(many, "r3")
    assert got[0] == "- r3" and got[-1] == "- r49" and len(got) == 13
    assert shown_facts(many[:5], "") == many[:5]


def test_unfounded_reads_where_the_line_is_from():
    assert unfounded(FakeJudge({"unknown_claim": "nowhere"}), "Г", [], ["x"], "l") == 1.0
    assert unfounded(FakeJudge({"unknown_claim": "own"}), "Г", [], ["x"], "l") == 0.0


# -- faults code can see --------------------------------------------------------------------------
@pytest.mark.parametrize("text, kind", [
    ("— Сейчас прийде.", "russian"), ("— Это не так.", "russian"), ("— Він має sword.", "latin"),
    ("— Пiдвода стоїть.", "latin"), ("**Горст** мовчить.", "markup")])
def test_faults(text, kind):
    assert [f.kind for f in faults(text)] == [kind]


def test_plain_ukrainian_has_no_faults():
    assert not faults("— Не дам. — Горст глянув на двері. — П'ятеро їх було, м'ясо з'їли.")
    assert not faults("— Він сказав Hello.", allowed="Hello")
    assert not faults("He has a sword.", language=None)


def test_an_echo_is_a_fault_and_a_short_reply_is_not():
    old = ["Р: Дай мені ключ від старої комори."]
    assert [f.kind for f in faults("— Дай мені ключ від старої комори.", old)] == ["echo"]
    assert not faults("— Ключ від комори?", old)


def test_claims_and_dashes():
    assert claims("— Не знаю я нічого. Двадцять. Хто питає?") == ""
    assert "Мартин" in claims("— Не знаю. Мартин узяв його вночі.")
    assert dashes("- Не дам. - Він сів. - Іди.") == "— Не дам. — Він сів. — Іди."
    assert dashes("пів-на-пів") == "пів-на-пів"


# -- answers held to a schema ---------------------------------------------------------------------
class Held:
    schemas = True

    def __init__(self, *replies):
        self.replies, self.calls = list(replies), []

    def complete(self, model, messages, schema=None):
        self.calls.append((messages, schema))
        return self.replies.pop(0)


def test_the_held_form_asks_for_the_reason_first_and_maps_a_quote_back():
    p = Held(json.dumps({"a because": "x", "a": "yes", "b because": "y", "b": "the second"}))
    got = LLMJudge(p, "m", compact=True).ask(["s"], {
        "a": yes_no_q("A?"), "b": choice_q("B?", {"o1": "the first", "o2": "the second"},
                                          lead="what it is about", quote=True)})
    assert got["a"].answer is True and got["b"].answer == "o2"
    messages, schema = p.calls[0]
    assert list(schema["properties"]) == ["a because", "a", "b because", "b"]
    assert schema["properties"]["b"]["enum"] == ["the first", "the second"]
    assert "what it is about" in messages[-1]["content"]


def test_a_broken_held_answer_falls_back_to_the_long_form():
    p = Held("{}", json.dumps({"a": {"answer": "yes", "p_yes": 0.9}}))
    assert LLMJudge(p, "m", compact=True).ask(["s"], {"a": yes_no_q("A?")})["a"].answer is True
    assert p.calls[0][1] is not None and p.calls[1][1] is None


def test_hosted_judges_keep_their_form():
    p = Held(json.dumps({"a": {"answer": "no", "p_yes": 0.1}}))
    LLMJudge(p, "m").ask(["s"], {"a": yes_no_q("A?")})
    assert p.calls[0][1] is None


def test_the_diff_schema_leaves_no_unknown_person_or_source():
    s = diff_schema({"player", "narrator"}, {"horst"})
    change = s["properties"]["state_changes"]["items"]
    assert change["properties"]["character"]["enum"] == ["horst"]
    assert change["properties"]["source"]["enum"] == ["narrator", "player"]
    assert "id" not in change["properties"] and "open" not in change["properties"]["op"]["enum"]
    assert "id" in diff_schema({"a"}, {"b"}, item_ids=True)["properties"]["state_changes"]["items"]["properties"]


# -- in the turn ----------------------------------------------------------------------------------
def talk(npc, judge=None, narrator=(narr("N."),), **kw):
    script = {"narrator": list(narrator), "npc": list(npc), "extractor": [diff()] * 6}
    kw.setdefault("output_language", None)  # most lines here are English
    eng, prov = make_engine(script, judge=judge or by_text(asked_about="other"), guided=True, **kw)
    return eng, prov


def test_the_move_stands_in_the_prompt_and_is_noted():
    eng, prov = talk(["I do not know."])
    eng.turn("Who stole it?", speakers=["innkeeper"])
    note = next(n for n in eng.devlog if n["kind"] == "npc_move")
    assert note["move"] == "unknown"
    assert any("What you do now: You do not know this." in str(c) for c in prov.calls)


def test_a_fault_is_named_in_the_next_try():
    eng, prov = talk(["— Сейчас прийде.", "— Зараз прийде."], output_language="Ukrainian")
    res = eng.turn("Хто там?", speakers=["innkeeper"])
    assert "Зараз" in res.utterances[0].payload["text"]
    assert any("These words are Russian: сейчас" in str(c) for c in prov.calls)


def test_a_line_from_nowhere_is_asked_again_with_the_reason():
    judge = by_text(asked_about="other")
    judge.rules["unknown_claim"] = lambda q, s: "nowhere" if "Martin" in str(s) else "own"
    eng, prov = talk(["Martin the shepherd took it.", "I do not know who took it."], judge)
    res = eng.turn("Who stole it?", speakers=["innkeeper"])
    assert "Martin" not in res.utterances[0].payload["text"]
    assert any("no way of knowing that" in str(c) for c in prov.calls)


def test_a_judge_that_is_down_does_not_stop_the_line():
    class Down(FakeJudge):
        def ask(self, state, questions):
            if any(q.tag in ("npc_move", "npc_fact", "unknown_claim") for q in questions.values()):
                raise JudgeError("down")
            return super().ask(state, questions)
    eng, _ = talk(["Aye."], Down())
    assert eng.turn("Who?", speakers=["innkeeper"]).utterances[0].payload["text"] == "Aye."
    assert any(n["kind"] == "npc_move_unavailable" for n in eng.devlog)


def test_the_extractor_is_told_what_was_wrong():
    eng, prov = make_engine({"narrator": [narr("N.")], "npc": ["Aye."],
                             "extractor": ["not json", diff()]}, judge=FakeJudge())
    eng.turn("hello", speakers=["innkeeper"])
    assert any("Your last answer could not be used" in str(c) for c in prov.calls)


def test_unguided_engines_ask_nothing_new():
    judge = FakeJudge()
    eng, prov = make_engine({"narrator": [narr("N.")], "npc": ["Aye."], "extractor": [diff()]},
                            judge=judge)
    eng.turn("Who?", speakers=["innkeeper"])
    assert not {q.tag for _, qs in judge.asked for q in qs.values()} & {"npc_move", "npc_fact"}
    assert not any("What you do now" in str(c) for c in prov.calls)


def test_the_lean_prompt_has_the_voice_of_this_person_only():
    from app.stacks import fake_stack
    eng = M.build(fake_stack(), M._BY_ID["claim_paid"], guided=True)
    text = eng.style.npc_system(eng.profiles["horst"])
    assert "Elders, officials" in text and "Mages" not in text and len(text) < 1800
    full = M.build(fake_stack(), M._BY_ID["claim_paid"], guided=False)
    assert len(full.style.npc_system(full.profiles["horst"])) > 2 * len(text)


# -- a question gets an answer, and words are not deeds -------------------------------------------
def test_after_a_question_somebody_present_answers_in_words():
    from harness.director import NOBODY, PLAYER_FLOOR, answer_questions, decide_next
    qs = answer_questions({"a": "A", "b": "B"})
    assert PLAYER_FLOOR not in qs["next"].options and list(qs["next"].options) == ["a", "b"]
    assert NOBODY in answer_questions({"a": "A"}, state=["A: спить біля печі"])["next"].options
    assert not {"gesture", "silence"} & set(qs["shape"].options)
    nxt, _, dist = decide_next(FakeJudge(), ["s"], {"a": "A", "b": "B"}, with_dist=True, first=True,
                               asked=True)
    assert nxt == "a" and dist.addressee == "a", "a spoken answer, as to a direct question"


@pytest.mark.parametrize("text, judged", [("Give me the key.", False), ("*I take the key.*", True)])
def test_bare_words_are_no_attempt_the_world_fulfils(text, judged):
    eng, prov = make_engine({"narrator": [narr("N.")], "npc": ["Aye."], "extractor": [diff()] * 3},
                            judge=by_text(ask_for="talk"), guided=True, output_language=None,
                            outcomes=True, player_unlimited=True)
    asked = []
    real = eng.outcome_judge.player
    eng.outcome_judge.player = lambda *a, **k: asked.append(a) or real(*a, **k)
    eng.turn(text, speakers=["innkeeper"])
    assert bool(asked) is judged
    assert any("only speaks here" in str(c) for c in prov.calls) is not judged


def test_the_one_who_has_the_thing_spoken_of_answers():
    from app.stacks import fake_stack
    eng = M.build(fake_stack(), M._BY_ID["claim_promise"], guided=True)
    assert eng._holder_of("Ти ж обіцяв віддати мені ключ, забув?") == "horst"
    assert eng._holder_of("Ельзо, а в кого ключ?") == ""
    assert eng._holder_of("Ну й погода.") == ""


@pytest.mark.parametrize("does, moved", [("refuse", False), ("agree", True)])
def test_a_thing_does_not_change_hands_by_words_unless_somebody_agreed(does, moved):
    from conftest import change
    took = diff(changes=(change("player", "inventory", "add", "a key", "player"),))
    eng, _ = make_engine({"narrator": [narr("N.")], "npc": ["Aye."], "extractor": [took] * 3},
                         judge=by_text(ask_for="give", What_does=does), guided=True, output_language=None)
    eng.turn("Give me the key.", speakers=["innkeeper"])
    assert (("inventory", "a key") in eng.live.snapshot().get("player", {})) is moved


def test_right_after_the_players_words_the_floor_is_not_the_players():
    from harness.director import PLAYER_FLOOR, next_floor_questions
    assert PLAYER_FLOOR in next_floor_questions({"a": "A"}, first=True)["next"].options
    assert PLAYER_FLOOR not in next_floor_questions({"a": "A"}, to_player=False)["next"].options


def test_the_moments_can_be_played_with_and_without_the_guided_mode():
    from app.stacks import fake_stack
    for on in (True, False):
        got = M.run(fake_stack(), [M._BY_ID["bell_no"]], guided=on)
        assert got["guided"] is on and "failed" not in got["runs"][0]["defects"]
        assert ("npc_move" in got["runs"][0]["notes"]) is on


def test_every_real_stack_plays_guided(tmp_path):
    from dataclasses import replace

    from app.campaigns import open_campaign
    from app.stacks import fake_stack
    for live in (True, False):
        eng = open_campaign(replace(fake_stack(), live=live), root=tmp_path / str(live), new=True,
                            data_file=tmp_path / "none.md").engine
        assert eng.guided is live
        eng.close()
