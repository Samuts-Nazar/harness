"""Hardening of the providers, the retry policy and replay. MockTransport and fakes only."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx
import pytest

from app.campaigns import Stack
from app.stacks import fake_stack
from harness.evalkit import session
from harness.evalkit.replay import Cassette, RecordingJudge, ReplayJudge
from harness.judge import DecisionJudge, Judge, JudgeError, yes_no_q
from harness.policy import set_catalog
from harness.providers import LocalProvider, OpenRouterProvider, ProviderError

M = "vendor/cheap-model"
MSG = [{"role": "user", "content": "hi"}]


@pytest.fixture(autouse=True)
def catalog():
    set_catalog({M: (0.1, 0.1)})
    yield
    set_catalog(None)


def _client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def _providers(handler):
    return [OpenRouterProvider("sk-test", client=_client(handler), retries=0, sleep=lambda s: None),
            LocalProvider(client=_client(handler), retries=0, sleep=lambda s: None)]


@pytest.mark.parametrize("body", [{}, {"choices": []}, {"choices": None}, {"choices": [{}]},
                                  {"choices": [{"message": None}]}, [], "text", 5, None])
def test_a_200_answer_without_a_message_is_a_provider_error(body):
    """Only ProviderError makes the engine try the role's fallback model."""
    for p in _providers(lambda req: httpx.Response(200, json=body)):
        with pytest.raises(ProviderError):
            p.complete(M, MSG)


def _sse(*chunks):
    out = b"".join(b"data: " + json.dumps(c, ensure_ascii=False).encode() + b"\n\n" for c in chunks)
    return out + b"data: [DONE]\n\n"


def test_stream_keeps_text_with_unicode_line_separators():
    """U+2028 and friends are legal unescaped inside a JSON string; they do not end an SSE line."""
    text = "раз\u2028два\u2029три\x85чотири"
    body = b": OPENROUTER PROCESSING\r\n\r\n" + _sse({"choices": [{"delta": {"content": text}}]})
    pieces = [body[i:i + 3] for i in range(0, len(body), 3)]   # splits inside UTF-8 characters
    for p in _providers(lambda req: httpx.Response(200, content=iter(pieces))):
        assert "".join(p.stream(M, MSG)) == text


def test_stream_chunks_that_are_not_objects_are_ignored():
    body = b"data: 5\n\ndata: null\n\ndata: []\n\n" + _sse({"choices": None}, {"choices": [None]},
                                                        {"choices": [{"delta": {"content": "ok"}}]})
    for p in _providers(lambda req: httpx.Response(200, content=body)):
        assert "".join(p.stream(M, MSG)) == "ok"


@pytest.fixture()
def server():
    """A real local HTTP server: header validation happens in the transport, not in a mock."""
    seen = []

    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            seen.append(self.headers["Authorization"])
            out = json.dumps({"choices": [{"message": {"content": "ok"}}],
                              "answers": {"q": {"noul": 0.9}}}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)

        def log_message(self, *a):
            pass

    s = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_address[1]}/", seen
    s.shutdown()
    s.server_close()


def test_a_key_with_a_stray_newline_is_sent_clean_and_never_quoted_in_an_error(server):
    """A key read from a file with Windows line ends: the header was refused and the error
    message carried the whole key."""
    url, seen = server
    client = httpx.Client(trust_env=False)
    p = OpenRouterProvider("sk-secret-123\r\n", client=client, retries=0)
    p.URL = url
    assert p.complete(M, MSG) == "ok"
    j = DecisionJudge("sk-secret-123\r\n", "typesafe/jev-1.13", client=client, url=url, retries=0)
    j.ask([], {"q": yes_no_q("?", tag="t")})
    assert seen == ["Bearer sk-secret-123"] * 2


@pytest.mark.parametrize("body", [[], "text", 5, {"answers": None}, {"answers": {"q": None}},
                                  {"answers": {"q": {}}}, {"usage": "x", "answers": {}}])
def test_a_malformed_decision_answer_is_a_judge_error(body):
    """Only JudgeError reaches the backup judge."""
    j = DecisionJudge("sk-test", "typesafe/jev-1.13", retries=0,
                      client=_client(lambda req: httpx.Response(200, json=body)))
    with pytest.raises(JudgeError):
        j.ask([], {"q": yes_no_q("?", tag="t")})


def test_a_recorded_judge_failure_replays_as_the_same_failure(tmp_path):
    """The engine survives a JudgeError; the replay of such a run must fail the same way."""
    class Broken(Judge):
        def ask(self, state, questions):
            raise JudgeError("down")

    cas = Cassette(tmp_path / "c.jsonl", {"turns": []})
    qs = {"q": yes_no_q("?", tag="t")}
    with pytest.raises(JudgeError):
        RecordingJudge(Broken(), cas).ask(["s"], qs)
    replay = ReplayJudge(tmp_path / "c.jsonl")
    with pytest.raises(JudgeError, match="down"):
        replay.ask(["s"], qs)
    assert replay.misses == []


def test_a_turn_error_is_reported_on_its_own_session_row_only(tmp_path):
    stack = fake_stack()
    inner, broken = stack.provider, []

    class Flaky:
        parallel_ok = False

        def complete(self, model, messages):
            if broken:
                raise RuntimeError("boom")
            return inner.complete(model, messages)

        def stream(self, model, messages):
            yield self.complete(model, messages)

    stack = Stack(Flaky(), stack.judge, stack.models, stack.spend, stack.live)

    class Turns(list):   # the provider breaks for the second turn only
        def __iter__(self):
            for i, text in enumerate(list.__iter__(self)):
                broken[:] = [True] if i == 1 else []
                yield text

    _, rows = session.play(stack, Turns(["Сідаю біля стійки.", "Замовляю пива.", "Дякую."]), tmp_path)
    assert [bool(r["error"]) for r in rows] == [False, True, False], rows
