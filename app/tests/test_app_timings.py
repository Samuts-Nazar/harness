"""Timing of a turn: the breakdown before the first word, the campaign's file, the report."""
from __future__ import annotations

import json
import time

import httpx
import pytest

from app import timings
from app.campaigns import Stack, open_campaign
from app.game import Game
from app.stacks import FakeUk, fake_judge, fake_stack
from harness import trace
from harness.judge import EscalatingJudge, FakeJudge, JudgmentLog, LoggingJudge
from harness.pipeline import ModelConfig
from harness.providers import OpenRouterProvider, ProviderError


def span(stage, start, end):
    return {"stage": stage, "start": start, "end": end}


def test_breakdown_follows_the_chain_the_first_word_waited_for():
    spans = [span("judge", 1.0, 2.0), span("narrator", 2.5, 6.0),
             span("judge", 3.0, 4.0),   # beside the narrator: nobody waited for it
             span("npc", 6.0, 9.0),     # still running when the first word came
             span("judge", 6.0, 7.0)]
    got = trace.before_first_word(spans, 7.5, waited=0.5)
    assert got == {"engine": 1.5, "judge": 2.0, "narrator": 3.5, "previous_turn": 0.5}
    assert sum(got.values()) == 7.5


def test_breakdown_without_calls_or_with_a_wait_longer_than_the_first_word():
    assert trace.before_first_word([], 0.4) == {"engine": 0.4}
    assert trace.before_first_word([span("judge", 0, 1)], 1.0, waited=3.0) == {"previous_turn": 1.0}


def test_sections_are_known_labels_only():
    got = trace.sections([{"role": "system", "content": "abc"},
                          {"role": "user", "content": "Таємний портрет\n\nWhat you know:\n- x\n\n"
                                                      "Recent conversation:\ny"}])
    assert got == {"system": 3, "other": 15, "knows": 18, "dialogue": 22}


def test_provider_notes_tokens_cache_provider_and_retries(monkeypatch):
    monkeypatch.setattr("harness.providers.check_model", lambda m: None)  # no price catalog here
    n = {"i": 0}

    def answer(req):
        n["i"] += 1
        if n["i"] == 1:
            return httpx.Response(503)
        return httpx.Response(200, json={
            "provider": "HostA", "choices": [{"message": {"content": "так"}}],
            "usage": {"prompt_tokens": 100, "completion_tokens": 5, "cost": 0.001,
                      "prompt_tokens_details": {"cached_tokens": 60}}})

    p = OpenRouterProvider("k", client=httpx.Client(transport=httpx.MockTransport(answer)),
                           sleep=lambda s: None)
    with trace.collect() as seen:
        assert p.complete("xiaomi/mimo-v2.6-flash", [{"role": "user", "content": "x"}]) == "так"
    assert seen["provider"] == "HostA" and seen["retries"] == 1 and seen["retry_wait_s"] > 0
    assert (seen["tokens_in"], seen["tokens_out"], seen["cached"], seen["usd"]) == (100, 5, 60, 0.001)


@pytest.mark.parametrize("answer", [{}, {"usage": None}, {"usage": [1]}, {"provider": 3},
                                    {"usage": {"prompt_tokens": "x", "prompt_tokens_details": []}}])
def test_odd_bookkeeping_never_fails_a_call(answer):
    with trace.collect() as seen:
        trace.note_answer(answer)
    assert seen == {}


def test_judge_spans_tell_the_escalation_apart():
    class Unsure(FakeJudge):
        def ask(self, state, questions):
            return {n: type(j)(j.answer, j.probabilities, 0.5) for n, j in
                    super().ask(state, questions).items()}

    log = JudgmentLog()
    LoggingJudge(EscalatingJudge(Unsure(), FakeJudge()), log).yes_no("?", tag="a")
    LoggingJudge(EscalatingJudge(FakeJudge(), FakeJudge()), log).yes_no("?", tag="b")
    first, second = log.spans
    assert first["tags"] == ["a"] and "escalation_s" in first
    assert "escalation_s" not in second and second["t1"] >= second["t0"]


def play(tmp_path, turns, provider=None):
    stack = fake_stack() if provider is None else Stack(
        provider, fake_judge(), ModelConfig("narrator", "npc", "extractor", "judge"))
    g = Game(lambda new: open_campaign(stack, root=tmp_path, new=new,
                                       data_file=tmp_path / "none.md"), pace=0.0, suggestions=False)
    for t in turns:
        g.start_turn(t)
        g.wait_idle()
    return g


def test_every_turn_writes_one_line_without_any_text(tmp_path):
    g = play(tmp_path, ["Сідаю до столу.", "Що сталося на млині?"])
    path = g.eng.campaign_dir / timings.FILE
    raw = path.read_text(encoding="utf-8")
    rows = [json.loads(x) for x in raw.splitlines()]
    assert len(rows) == 2 and not any(r["failed"] for r in rows)
    for r in rows:
        assert sum(r["before_first_word"].values()) == pytest.approx(r["first_word_s"], abs=0.02)
        assert {c["stage"] for c in r["calls"]} >= {"judge", "npc", "extractor"}
    for text in ("млині", "столу", "Горст", "Ельза", "Рагнар"):
        assert text not in raw


def test_slow_narrator_is_named_as_the_cause(tmp_path):
    class Slow(FakeUk):
        def complete(self, model, messages):
            if "narrator" in messages[0]["content"]:
                time.sleep(0.3)
            return super().complete(model, messages)

    g = play(tmp_path, ["Сідаю до столу."], Slow())
    [r] = timings.load(g.eng.campaign_dir)
    assert max(r["before_first_word"], key=r["before_first_word"].get) == "narrator"


def test_failed_turn_is_written_as_failed(tmp_path):
    class Broken(FakeUk):
        def complete(self, model, messages):
            raise ProviderError("down")

    g = play(tmp_path, ["Сідаю до столу."], Broken())
    [r] = timings.load(g.eng.campaign_dir)
    assert r["failed"] and r["first_word_s"] is None
    assert "не вдалося: 1" in timings.report([r])


def test_unwritable_file_does_not_touch_the_turn(tmp_path):
    g = play(tmp_path, [])
    (g.eng.campaign_dir / timings.FILE).mkdir()
    g.start_turn("Сідаю до столу.")
    g.wait_idle()
    assert g.phase == "idle" and any(e["kind"] == "npc" for e in g.transcript)
    assert g.debug["error"] is None


def test_report_names_growth_provider_and_cut_lines_are_skipped(tmp_path):
    def r(i):
        return {"first_word_s": 4.0, "failed": False, "usd": 0.001, "trouble": {"npc_line_rejected": 1},
                "before_first_word": {"npc": 3.0, "judge": 1.0},
                "calls": [{"stage": "npc", "start": 1.0, "end": 4.0, "model": "m", "provider": "HostB",
                           "chars_in": 1000 + 500 * i, "sections": {"knows": 500 * i, "system": 1000},
                           "tokens_in": 100, "cached": 25},
                          {"stage": "judge", "start": 0, "end": 1, "tags": ["x"], "escalation_s": 0.5}]}
    for i in range(20):
        timings.append(tmp_path, r(i))
    with (tmp_path / timings.FILE).open("a", encoding="utf-8") as f:
        f.write('{"first_wo')
    rows = timings.load(tmp_path)
    assert len(rows) == 20
    text = timings.report(rows)
    assert "репліки персонажів: 3.0 с (75%)" in text and "HostB: 20 разів" in text
    assert "«що знає персонаж»: +7500" in text and "25% вхідних" in text
    assert "до другого судді пішло 20" in text and "npc_line_rejected: 20" in text
    assert "потрібно хоча б 20" not in text


def test_command_reads_the_current_campaign(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(timings, "CAMPAIGNS", tmp_path)
    assert timings.folder_of("x", tmp_path) == tmp_path / "x"
    g = play(tmp_path, ["Сідаю до столу."])
    assert timings.folder_of(None, tmp_path) == g.eng.campaign_dir
    assert timings.main([str(g.eng.campaign_dir)]) == 0
    assert "Перше слово" in capsys.readouterr().out
    assert timings.main([str(tmp_path / "nothing")]) == 1


def test_canon_guard_judgments_and_searches_are_timed_too():
    from harness.canon.embed import HashEmbedder
    from harness.judge import TimedJudge

    spans: list = []
    TimedJudge(FakeJudge(), spans).yes_no("?", tag="canon_drift")
    emb = trace.TimedEmbedder(HashEmbedder(), spans)
    assert emb.model == "hash-trigram" and emb.dim == 256 and len(emb.embed(["а", "б"])) == 2
    r = timings.row([], [{**s, "t0": 1.0, "t1": 2.0} for s in spans], [], t0=0.0, first_word=2.0,
                    fast_s=2.0, waited=0.0, failed=False, usd=0.0)
    assert [c["stage"] for c in r["calls"]] == ["judge", "embedding"]
