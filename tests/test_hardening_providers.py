"""Hardening of the providers, the retry policy and replay. MockTransport and fakes only."""
import json

import httpx
import pytest

from harness.policy import Spend, set_catalog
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
