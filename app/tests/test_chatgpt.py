"""Sign in with ChatGPT (harness/chatgpt.py) and the game on the plan, against a stand-in for OpenAI."""
import base64
import hashlib
import json
import random
import time
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from starlette.testclient import TestClient

from app import stacks, window
from app.game import explain
from harness import chatgpt
from harness.chatgpt import (
    API, DISCOVERY, ISSUER, JWKS, PLAN_SCOPE, SCOPES, TOKEN, Account, ChatGPTError, ChatGPTProvider, Login, Routed)
from harness.judge import JudgeError
from harness.providers import ProviderError

MSG = [{"role": "system", "content": "Ти оповідач."}, {"role": "user", "content": "Далі."}]
H = {"X-Harness": "1"}


def _prime(bits, rnd):
    while True:
        p = rnd.getrandbits(bits) | (3 << (bits - 2)) | 1
        if all(p % q for q in (3, 5, 7, 11, 13, 17, 19, 23, 29, 31)) and pow(2, p - 1, p) == 1 and (p - 1) % 65537:
            return p


@pytest.fixture(scope="module")
def rsa():
    rnd = random.Random(7)
    p, q = _prime(1024, rnd), _prime(1024, rnd)
    return p * q, pow(65537, -1, (p - 1) * (q - 1))


def b64(x):
    raw = x if isinstance(x, bytes) else json.dumps(x).encode()
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


class OpenAI:
    """The addresses the game uses, with one account."""

    def __init__(self, rsa):
        self.n, self.d = rsa
        self.seen, self.refreshes, self.claims, self.scope = [], 0, {}, SCOPES
        self.answers = []  # for /responses: httpx.Response or an exception; empty: a good one
        self.refresh_error = None
        self.client = httpx.Client(transport=httpx.MockTransport(self.handle))

    def id_token(self, **claims):
        body = {"iss": ISSUER, "aud": "oaiapp_1", "sub": "u1", "email": "a@example.com",
                "exp": time.time() + 3600, "nonce": "", **claims, **self.claims}
        text = f"{b64({'alg': 'RS256', 'kid': 'k'})}.{b64(body)}"
        block = b"\x00\x01" + b"\xff" * 202 + b"\x00" + bytes.fromhex(
            "3031300d060960864801650304020105000420") + hashlib.sha256(text.encode()).digest()
        return f"{text}.{b64(pow(int.from_bytes(block, 'big'), self.d, self.n).to_bytes(256, 'big'))}"

    def handle(self, r):
        url = str(r.url)
        self.seen.append(r)
        if url == JWKS:
            return httpx.Response(200, json={"keys": [{"kid": "k", "kty": "RSA", "use": "sig", "e": b64(b"\1\0\1"),
                                                       "n": b64(self.n.to_bytes(256, "big"))}]})
        if url == DISCOVERY:
            return httpx.Response(200, json={"revocation_endpoint": ISSUER + "/revoke"})
        if url == ISSUER + "/revoke":
            return httpx.Response(200)
        if url == TOKEN:
            f = {k: v[0] for k, v in parse_qs(r.content.decode()).items()}
            if f["grant_type"] == "refresh_token":
                if self.refresh_error:
                    return self.refresh_error
                self.refreshes += 1
            got = {"access_token": f"at-{self.refreshes}", "refresh_token": f"rt-{self.refreshes}",
                   "expires_in": 3600, "scope": self.scope}
            if f["grant_type"] != "refresh_token":
                got["id_token"] = self.id_token(nonce=self.nonce)
            return httpx.Response(200, json=got)
        if url == API + "/models":
            return httpx.Response(200, json={"models": [
                {"slug": "hidden", "visibility": "hide"},
                {"slug": "gpt-big", "display_name": "GPT Big", "visibility": "list",
                 "supported_reasoning_levels": [{"effort": "low"}, {"effort": "high"}]},
                {"slug": "gpt-luna", "display_name": "GPT Luna", "visibility": "list",
                 "supported_reasoning_levels": [{"effort": "none"}, {"effort": "low"}]}]})
        assert url == API + "/responses"
        got = self.answers.pop(0) if self.answers else said("Так", ".")
        if isinstance(got, Exception):
            raise got
        return got

    def posts(self, url):
        return [r for r in self.seen if str(r.url) == url]


def events(*evs):
    return httpx.Response(200, text="".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in evs))


def said(*parts):
    return events(*({"type": "response.output_text.delta", "delta": p} for p in parts),
                  {"type": "response.completed", "response": {}})


def refused(status, code):
    return httpx.Response(status, json={"error": {"code": code}})


@pytest.fixture
def openai(rsa):
    return OpenAI(rsa)


@pytest.fixture
def account(tmp_path, openai):
    a = Account(tmp_path / "chatgpt.json", client=openai.client)
    a.signed({"access_token": "at-0", "refresh_token": "rt-0", "expires_in": 3600, "scope": SCOPES},
             "oaiapp_1", {"sub": "u1", "email": "a@example.com"})
    return a


def provider(account, openai, **kw):
    return ChatGPTProvider(account, client=openai.client, sleep=lambda s: None, **kw)


def come_back(login, openai, **more):
    """The browser after the player agreed."""
    q = {k: v[0] for k, v in parse_qs(urlsplit(login.url).query).items()}
    openai.nonce = q["nonce"]
    back = {"code": "c0de", "state": q["state"], "client_id": "oaiapp_1", **more}
    r = httpx.get(q["redirect_uri"], params={k: v for k, v in back.items() if v}, trust_env=False)
    return q, r


def test_first_sign_in_registers_the_game_and_saves_the_account(tmp_path, openai, capsys):
    a = Account(tmp_path / "chatgpt.json", client=openai.client)
    login = Login(a, port=0)
    # somebody else's page cannot end the sign-in
    assert httpx.get(login.redirect, params={"code": "x", "state": "y"}, trust_env=False).status_code == 404
    q, page = come_back(login, openai)
    assert login.wait(5) is None and "Готово" in page.text and "c0de" not in page.text
    assert q["client_id"] == "dynamic_agent_client" and q["agent_name_hint"] == "Harness"
    assert q["redirect_uri"].startswith("http://127.0.0.1:") and q["scope"] == SCOPES
    f = {k: v[0] for k, v in parse_qs(openai.posts(TOKEN)[0].content.decode()).items()}
    assert f["client_id"] == "oaiapp_1" and f["redirect_uri"] == q["redirect_uri"] and "client_secret" not in f
    assert b64(hashlib.sha256(f["code_verifier"].encode()).digest()) == q["code_challenge"]
    again = Account(tmp_path / "chatgpt.json", client=openai.client)
    assert again.signed_in and again.email == "a@example.com" and again.host_id() == q["ext_agent_host_id"]
    if window.sys.platform != "win32":
        assert (tmp_path / "chatgpt.json").stat().st_mode & 0o777 == 0o600
    assert not list(tmp_path.glob(".chatgpt-*")) and "at-0" not in "".join(capsys.readouterr())
    later = Login(again, port=0)  # the same registration, no second one
    assert "client_id=oaiapp_1" in later.url and "agent_name_hint" not in later.url
    come_back(later, openai, client_id="")
    assert later.wait(5) is None
    assert "client_id=dynamic_agent_client" in (other := Login(again, port=0, fresh=True)).url
    other.cancel()
    assert other.wait() and again.signed_in  # a sign-in that was given up changes nothing


@pytest.mark.parametrize("wrong", [{"nonce": "old"}, {"aud": "oaiapp_2"}, {"exp": 1}, {"iss": "https://evil"}])
def test_an_id_token_for_something_else_is_refused(tmp_path, openai, wrong):
    openai.claims = wrong
    a = Account(tmp_path / "c.json", client=openai.client)
    login = Login(a, port=0)
    come_back(login, openai)
    assert "перевірку" in login.wait(5) and not a.signed_in


def test_a_forged_signature_is_refused(openai):
    keys = [{"kid": "k", "kty": "RSA", "e": b64(b"\1\0\1"), "n": b64(openai.n.to_bytes(256, "big"))}]
    good = openai.id_token(nonce="n")
    assert chatgpt.read_id_token(good, keys, "oaiapp_1", "n", time.time())["sub"] == "u1"
    head, _, sig = good.split(".")
    forged = b64({"iss": ISSUER, "aud": "oaiapp_1", "sub": "u2", "exp": time.time() + 99, "nonce": "n"})
    for bad in (f"{head}.{forged}.{sig}", f"{b64({'alg': 'none', 'kid': 'k'})}.{forged}.", "x", "a.b.c"):
        with pytest.raises(ValueError):
            chatgpt.read_id_token(bad, keys, "oaiapp_1", "n", time.time())


def test_refusals_are_told_and_save_nothing(tmp_path, openai):
    a = Account(tmp_path / "c.json", client=openai.client)
    login = Login(a, port=0)
    come_back(login, openai, code="", error="access_denied")
    assert "дозволити" in login.wait(5)
    openai.scope = "openid email"
    login = Login(a, port=0)
    come_back(login, openai)
    assert "без дозволу" in login.wait(5) and not a.signed_in
    assert Login(a, port=0).wait(0.01)  # nobody came


def test_another_account_does_not_replace_the_registered_one(account, openai):
    openai.claims = {"sub": "u2"}
    login = Login(account, port=0)
    come_back(login, openai)
    assert "інший акаунт" in login.wait(5) and account.data["subject"] == "u1" and account.signed_in


def test_the_request_has_only_what_this_route_takes(account, openai):
    p = provider(account, openai, efforts={"gpt-luna": ["none", "low"]})
    assert p.complete("chatgpt/gpt-luna", MSG) == "Так."
    r = openai.posts(API + "/responses")[0]
    assert r.headers["authorization"] == "Bearer at-0"
    assert json.loads(r.content) == {
        "model": "gpt-luna", "store": False, "stream": True, "instructions": "Ти оповідач.",
        "input": [{"role": "user", "content": "Далі."}], "reasoning": {"effort": "none"}}


def test_tokens_are_renewed_before_the_end_and_after_a_refusal(account, openai):
    p = provider(account, openai)
    account.data["expires_at"] = time.time() + 5
    p.complete("m", MSG)
    assert openai.refreshes == 1
    openai.answers = [refused(401, "")]
    assert p.complete("m", MSG) == "Так." and openai.refreshes == 2
    saved = json.loads(account.path.read_text(encoding="utf-8"))
    assert saved["refresh_token"] == "rt-2" and saved["access_token"] == "at-2"
    openai.answers = [refused(401, ""), refused(401, "")]
    with pytest.raises(ChatGPTError):
        p.complete("m", MSG)  # once, not for ever


def test_an_ended_session_asks_to_sign_in_but_a_passing_fault_does_not(account, openai):
    account.data["expires_at"] = 0
    openai.refresh_error = httpx.Response(503)
    with pytest.raises(ProviderError):
        account.token()
    assert account.signed_in
    openai.refresh_error = httpx.Response(400, json={"error": "invalid_grant"})
    with pytest.raises(ChatGPTError) as e:
        account.token()
    assert not account.signed_in and account.data["client_id"] == "oaiapp_1" and "увійдіть" in explain(e.value)


def test_the_limit_stops_at_once_and_is_told(account, openai):
    code = chatgpt.LIMIT
    for answer in (refused(429, code), events({"type": "response.failed", "response": {"error": {"code": code}}})):
        openai.seen.clear()
        openai.answers = [answer]
        with pytest.raises(ChatGPTError) as e:
            provider(account, openai).complete("m", MSG)
        assert len(openai.posts(API + "/responses")) == 1 and "Ліміт підписки" in explain(e.value)
    try:
        raise JudgeError("judge") from e.value
    except JudgeError as under:
        assert "Ліміт підписки" in explain(under)


def test_passing_faults_are_repeated_and_a_cut_answer_is_not_used(account, openai):
    openai.answers = [httpx.Response(503, json={"detail": "x"}), httpx.ConnectError("x"), said("Добре")]
    assert provider(account, openai).complete("m", MSG) == "Добре"
    openai.answers = [events({"type": "response.output_text.delta", "delta": "Пів"})]
    with pytest.raises(ProviderError):
        provider(account, openai).complete("m", MSG)
    openai.answers = [refused(400, "")] * 2
    with pytest.raises(ProviderError):
        provider(account, openai).complete("m", MSG)
    assert len(openai.answers) == 1  # a wrong request is not repeated


def test_a_model_without_this_effort_decides_itself(account, openai):
    openai.answers = [httpx.Response(400, json={"error": {"code": "x", "param": "reasoning.effort"}})]
    p = provider(account, openai)
    assert p.complete("m", MSG) == "Так."
    assert "reasoning" not in json.loads(openai.posts(API + "/responses")[-1].content)


def test_sign_out_revokes_and_keeps_the_registration(account, openai):
    assert account.sign_out() and not account.signed_in
    assert b"token=rt-0" in openai.posts(ISSUER + "/revoke")[0].content
    assert "rt-0" not in account.path.read_text(encoding="utf-8") and account.data["client_id"] == "oaiapp_1"


def test_the_plan_writes_and_openrouter_checks(account, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "k" * 12)
    s = stacks.chatgpt_stack(account, 0.5, "gpt-luna")
    m = s.models
    assert m.narrator == m.npc == m.assistant == "chatgpt/gpt-luna" and s.live and not s.local
    assert not (m.narrator_fallback or m.npc_fallback or m.assistant_fallback)  # never a paid one in its place
    assert "/" in m.extractor and not m.extractor.startswith("chatgpt/") and isinstance(s.provider, Routed)

    class Paid:
        def complete(self, model, messages):
            return "paid"
    s.provider.paid, s.provider.plan = Paid(), type("P", (), {"complete": lambda *a: "plan"})()
    assert s.provider.complete(m.narrator, MSG) == "plan" and s.provider.complete(m.extractor, MSG) == "paid"
    monkeypatch.setenv("OPENROUTER_API_KEY", "")
    s = stacks.chatgpt_stack(account, 0.5, "gone")
    assert s.models.narrator == "chatgpt/gpt-big" and s.models.extractor == "chatgpt/gpt-luna"
    assert s.local and isinstance(s.provider, ChatGPTProvider)


def test_the_window_signs_in_and_starts(tmp_path, openai, monkeypatch):
    monkeypatch.setenv(window.KEY, "")
    urls, built = [], []
    shell = window.Shell(tmp_path, account=Account(tmp_path / "chatgpt.json", client=openai.client),
                         browse=lambda u: urls.append(u) or True)

    class Game:
        def close(self):
            pass
    shell.build = lambda a: built.append(a) or Game()

    def ask(c, **what):
        r = c.post("/app/chatgpt", json=what, headers=H)
        assert "at-0" not in r.text and "rt-0" not in r.text
        return r.json()
    with TestClient(shell) as c:
        assert c.post("/app/chatgpt", json={"do": "login"}).status_code == 403 and not urls
        start = {"mode": "chatgpt", "budget": 1, "plan": "gpt-luna"}
        assert "увійдіть" in c.post("/app/start", json=start, headers=H).json()["error"]
        assert ask(c, do="login")["waiting"]
        first = shell.login
        assert not ask(c, do="cancel")["waiting"]
        assert ask(c, do="login")["waiting"] and shell.login is not first
        come_back(shell.login, openai)
        for _ in range(100):
            if not (s := ask(c, do="look"))["waiting"]:
                break
            time.sleep(0.05)
        assert s["signed"] and not s["error"] and s["email"] == "a@example.com"
        assert c.get("/app/status").json()["chatgpt"] is True
        assert ask(c, do="models")["models"] == [["gpt-big", "GPT Big"], ["gpt-luna", "GPT Luna"]]
        assert c.post("/app/start", json=start, headers=H).status_code == 200
    assert built[0].chatgpt and built[0].writer == "gpt-luna" and built[0].account is shell.account
    assert window.Shell(tmp_path).saved()["plan"] == "gpt-luna"


def test_a_whole_turn_on_the_plan_alone(account, openai, tmp_path, monkeypatch):
    """The engine through this provider: every request keeps to what the route takes."""
    monkeypatch.setenv("OPENROUTER_API_KEY", "")
    fake = stacks.FakeUk()

    def handle(r):
        if str(r.url) == API + "/responses":
            openai.seen.append(r)
            b = json.loads(r.content)
            assert set(b) <= {"model", "store", "stream", "instructions", "input", "reasoning"} and b["input"]
            return said(fake.complete(b["model"], [{"role": "system", "content": b["instructions"]}, *b["input"]]))
        return openai.handle(r)
    client = httpx.Client(transport=httpx.MockTransport(handle))
    s = stacks.chatgpt_stack(account, 0.5, "gpt-big")
    s.provider._client, s.judge = client, stacks.fake_judge()
    from app.campaigns import open_campaign
    camp = open_campaign(s, root=tmp_path / "campaigns", new=True, data_file=tmp_path / "none.md")
    try:
        out = camp.engine.turn("Скільки ви готові заплатити?")
        assert out is not None and len(openai.posts(API + "/responses")) >= 2
    finally:
        camp.engine.close()


def test_plan_scope_is_asked_for():
    assert PLAN_SCOPE in SCOPES.split() and "offline_access" in SCOPES
