"""ChatGPT plan usage: OpenAI's own "Sign in with ChatGPT" for apps that run on the player's computer.

https://developers.openai.com/siwc/token-sharing-open-source (read 2026-12-24). The browser signs in and
returns to a listener on 127.0.0.1; the app registers itself, there is no secret and no API key. Requests
go to the public Responses API and are counted against the player's plan, never billed elsewhere.
The tokens live in one file on this computer and never get into a message or a log."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import tempfile
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable, Iterator
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx

from .policy import Spend
from .providers import Messages, ProviderError, _lines
from .retry import backoff_delay

ISSUER = "https://auth.openai.com"
AUTHORIZE = ISSUER + "/api/accounts/authorize"
TOKEN = ISSUER + "/api/accounts/oauth/token"
JWKS = ISSUER + "/.well-known/jwks.json"
DISCOVERY = ISSUER + "/.well-known/openid-configuration"
API = "https://api.openai.com/v1"
USAGE_URL = "https://chatgpt.com/settings/usage"
PLAN_SCOPE = "chatgpt.tokens.use.direct"
SCOPES = f"openid profile email offline_access resource.invoke {PLAN_SCOPE}"
NEW_CLIENT = "dynamic_agent_client"  # only starts a registration; the callback returns the real id
APP_NAME = "Harness"
PORT, PATH = 1455, "/auth/callback"  # another port may be used; the path must stay
PREFIX = "chatgpt/"  # before a model name that the plan serves
LOGIN_S = 300.0
# a refresh that will never work again: the player has to sign in once more
DEAD = frozenset({"invalid_grant", "invalid_refresh_token", "token_expired", "refresh_token_expired",
                  "refresh_token_invalidated", "refresh_token_reused"})
LIMIT = "subscription_sharing_usage_limit_exceeded"
PASSING = frozenset({"subscription_sharing_usage_unavailable", "subscription_sharing_user_unavailable",
                     "server_error", "rate_limit_exceeded", "server_is_overloaded"})


class ChatGPTError(ProviderError):
    """Not to be repeated; `told` is what the player reads."""

    def __init__(self, told: str, code: str = "") -> None:
        super().__init__(f"ChatGPT: {code or told}")
        self.told = told


OFFLINE = "Немає зв'язку з OpenAI. Перевірте інтернет і спробуйте ще раз."
SIGN_IN_AGAIN = "Вхід у ChatGPT більше не діє. Перезапустіть гру й увійдіть ще раз."
TOLD = {
    LIMIT: "Ліміт підписки ChatGPT вичерпано. Подивіться його в налаштуваннях ChatGPT (Usage) або "
           "перезапустіть гру з іншою моделлю.",
    "subscription_sharing_user_not_eligible": "Ця підписка ChatGPT не дозволяє гру через сторонню програму. "
                                              "Потрібні Plus або Pro.",
    "subscription_sharing_invalid_user": SIGN_IN_AGAIN,
}


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _signed(message: bytes, signature: bytes, n: int, e: int) -> bool:
    """RS256 (RSASSA-PKCS1-v1_5, SHA-256): the whole padded block is rebuilt and compared."""
    size = (n.bit_length() + 7) // 8
    if n.bit_length() < 2048 or len(signature) != size or int.from_bytes(signature, "big") >= n:
        return False
    digest = bytes.fromhex("3031300d060960864801650304020105000420") + hashlib.sha256(message).digest()
    want = b"\x00\x01" + b"\xff" * (size - len(digest) - 3) + b"\x00" + digest
    got = pow(int.from_bytes(signature, "big"), e, n).to_bytes(size, "big")
    return hmac.compare_digest(got, want)


def read_id_token(token: str, keys: list[dict[str, Any]], client_id: str, nonce: str, now: float) -> dict[str, Any]:
    """The claims of an ID token that OpenAI signed for this client and this sign-in; else ValueError."""
    try:
        head, body, sig = token.split(".")
        h, claims, signature = json.loads(_unb64(head)), json.loads(_unb64(body)), _unb64(sig)
        key = next(k for k in keys if k.get("kid") == h["kid"] and k.get("kty") == "RSA"
                   and k.get("use", "sig") == "sig")
        n, e = (int.from_bytes(_unb64(key[x]), "big") for x in ("n", "e"))
        aud = claims["aud"] if isinstance(claims["aud"], list) else [claims["aud"]]
        good = (h["alg"] == "RS256" and _signed(f"{head}.{body}".encode(), signature, n, e)
                and claims["iss"] == ISSUER and client_id in aud and float(claims["exp"]) > now - 60
                and hmac.compare_digest(str(claims["nonce"]), nonce) and bool(claims["sub"]))
    except (ValueError, KeyError, TypeError, StopIteration, AttributeError) as err:
        raise ValueError("unreadable ID token") from err
    if not good:
        raise ValueError("ID token refused")
    return dict(claims)


class Account:
    """One signed-in ChatGPT account in one file (0600). Thread-safe."""

    def __init__(self, path: Path | str, *, client: httpx.Client | None = None,
                 now: Callable[[], float] = time.time) -> None:
        self.path, self.now = Path(path), now
        self.http = client or httpx.Client(timeout=30)
        self._lock = threading.RLock()
        try:
            got = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            got = {}
        self.data: dict[str, Any] = got if isinstance(got, dict) else {}

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix=".chatgpt-")  # owner-only from the start
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(self.data, f)
            os.replace(tmp, self.path)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise

    @property
    def signed_in(self) -> bool:
        return bool(self.data.get("refresh_token") and PLAN_SCOPE in self.data.get("scopes", ()))

    @property
    def email(self) -> str:
        return str(self.data.get("email") or "")

    def host_id(self) -> str:
        with self._lock:
            if not self.data.get("ext_agent_host_id"):
                self.data["ext_agent_host_id"] = f"urn:uuid:{uuid.uuid4()}"
                self._save()
            return str(self.data["ext_agent_host_id"])

    def _take(self, got: dict[str, Any]) -> None:
        self.data["access_token"] = str(got["access_token"])
        self.data["expires_at"] = self.now() + float(got.get("expires_in") or 3600)
        if got.get("refresh_token"):
            self.data["refresh_token"] = got["refresh_token"]
        if got.get("scope"):
            self.data["scopes"] = str(got["scope"]).split()

    def signed(self, got: dict[str, Any], client_id: str, claims: dict[str, Any]) -> None:
        """A finished sign-in replaces whatever account was here; this computer's id stays."""
        with self._lock:
            host = self.host_id()
            self.data = {"ext_agent_host_id": host, "client_id": client_id, "issuer": ISSUER,
                         "subject": claims["sub"], "email": claims.get("email") or ""}
            self._take(got)
            self._save()

    def token(self, stale: str = "") -> str:
        """An access token good for the next minutes. `stale`: the one just refused."""
        with self._lock:  # one refresh at a time: the refresh token is replaced by each
            if not self.signed_in:
                raise ChatGPTError(SIGN_IN_AGAIN, "not signed in")
            have = str(self.data.get("access_token") or "")
            if have and have != stale and float(self.data.get("expires_at") or 0) > self.now() + 120:
                return have
            try:
                r = self.http.post(TOKEN, data={
                    "grant_type": "refresh_token", "client_id": self.data["client_id"],
                    "refresh_token": self.data["refresh_token"], "resource": API})
                got = r.json()
            except (httpx.HTTPError, ValueError) as e:
                raise ProviderError(f"ChatGPT: token refresh failed ({type(e).__name__})") from e
            if r.status_code != 200 or not isinstance(got, dict) or not got.get("access_token"):
                if _code(got) in DEAD:
                    self._forget()
                    raise ChatGPTError(SIGN_IN_AGAIN, _code(got))
                raise ProviderError(f"ChatGPT: token refresh failed (HTTP {r.status_code})")
            self._take(got)
            self._save()
            return str(self.data["access_token"])

    def _forget(self) -> None:
        for k in ("access_token", "refresh_token", "expires_at", "scopes"):
            self.data.pop(k, None)
        self._save()

    def sign_out(self) -> bool:
        """True when OpenAI confirmed it; the tokens are gone from this computer either way."""
        with self._lock:
            done, token = False, self.data.get("refresh_token")
            if token:
                try:
                    url = self.http.get(DISCOVERY).raise_for_status().json()["revocation_endpoint"]
                    if str(url).startswith(ISSUER + "/"):
                        done = self.http.post(url, data={
                            "token": token, "token_type_hint": "refresh_token",
                            "client_id": self.data["client_id"]}).status_code == 200
                except (httpx.HTTPError, ValueError, KeyError, TypeError):
                    pass
            self._forget()
            return done

    def models(self) -> list[dict[str, Any]]:
        """What this account may use, in OpenAI's order: slug, name and the efforts it takes."""
        token = self.token()
        try:
            r = self.http.get(API + "/models", headers={"Authorization": f"Bearer {token}"})
            if r.status_code == 401:
                r = self.http.get(API + "/models", headers={"Authorization": f"Bearer {self.token(token)}"})
        except httpx.HTTPError as e:
            raise ChatGPTError(OFFLINE, type(e).__name__) from e
        if r.status_code != 200:
            raise _refused(r.status_code, r.text)
        body, out = _json(r.text), []
        for m in body.get("models") or [] if isinstance(body, dict) else []:
            if isinstance(m, dict) and m.get("visibility") == "list" and m.get("slug"):
                levels = [x.get("effort") if isinstance(x, dict) else x
                          for x in m.get("supported_reasoning_levels") or []]
                out.append({"slug": str(m["slug"]), "name": str(m.get("display_name") or m["slug"]),
                            "efforts": [str(x) for x in levels if x]})
        if not out:
            raise ChatGPTError("ChatGPT не показав жодної моделі для цього акаунта.", "no models")
        return out


def _code(body: Any) -> str:
    e = body.get("error") if isinstance(body, dict) else None
    return str(e.get("code") or "") if isinstance(e, dict) else str(e or "")


def _param(body: Any) -> str:
    e = body.get("error") if isinstance(body, dict) else None
    return str(e.get("param") or "") if isinstance(e, dict) else ""


def _json(text: str) -> Any:
    try:
        return json.loads(text)
    except ValueError:
        return {}


def _refused(status: int, text: str) -> ProviderError:
    code = _code(_json(text))
    if code in TOLD:
        return ChatGPTError(TOLD[code], code)
    if status in (401, 403):
        return ChatGPTError("ChatGPT не прийняв запит (код "
                            f"{status}). Увійдіть ще раз або перевірте підписку.", code or f"HTTP {status}")
    return ProviderError(f"ChatGPT: HTTP {status} {code}".rstrip())


class Login:
    """One sign-in: `url` is for the system browser, `wait` returns when the browser came back."""

    def __init__(self, account: Account, *, port: int = PORT, fresh: bool = False) -> None:
        """`fresh`: another ChatGPT account than the one registered here before."""
        self.account = account
        self.state, self.nonce, self.verifier = (secrets.token_urlsafe(32) for _ in range(3))
        self.answer: dict[str, str] = {}
        self._came = threading.Event()
        login = self

        class Back(BaseHTTPRequestHandler):
            def do_GET(self) -> None:  # noqa: N802
                at = urlsplit(self.path)
                got = {k: v[0] for k, v in parse_qs(at.query).items()}
                ours = at.path == PATH and hmac.compare_digest(got.get("state", "").encode(), login.state.encode())
                if ours and not login._came.is_set():
                    login.answer = got
                    login._came.set()
                text = ("Готово. Поверніться до вікна гри." if ours and "code" in got else
                        "Вхід не завершено. Поверніться до вікна гри й спробуйте ще раз.")
                raw = ("<!doctype html><html lang=uk><meta charset=utf-8><title>Harness</title>"
                       "<body style='background:#1c1916;color:#e9dec9;font:22px Georgia,serif;"
                       f"padding:12vh 8vw'>{text}").encode()
                self.send_response(200 if ours else 404)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(raw)

            def log_message(self, *a: Any) -> None:  # the address holds the code
                pass

        class Listener(ThreadingHTTPServer):
            allow_reuse_address = os.name != "nt"  # on Windows it would let another program share the port
            daemon_threads = True

        try:
            self.server = Listener(("127.0.0.1", port), Back)
        except OSError:  # taken: any free one will do
            self.server = Listener(("127.0.0.1", 0), Back)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.redirect = f"http://127.0.0.1:{self.server.server_port}{PATH}"
        # somebody who signed in here before keeps the registration
        self.client_id = "" if fresh else str(account.data.get("client_id") or "")
        q = {"client_id": self.client_id or NEW_CLIENT, "ext_agent_host_id": account.host_id(),
             "response_type": "code", "redirect_uri": self.redirect, "scope": SCOPES, "resource": API,
             "state": self.state, "nonce": self.nonce, "code_challenge_method": "S256",
             "code_challenge": _b64(hashlib.sha256(self.verifier.encode()).digest())}
        if self.client_id:
            if account.email:
                q["login_hint"] = account.email
        else:
            q["agent_name_hint"] = APP_NAME
        self.url = f"{AUTHORIZE}?{urlencode(q)}"

    def cancel(self) -> None:
        self._came.set()

    def wait(self, timeout: float = LOGIN_S) -> str | None:
        """None when signed in, else what to tell the player."""
        try:
            self._came.wait(timeout)
        finally:
            self.server.shutdown()
            self.server.server_close()
        got = self.answer
        if not got.get("code"):
            return ("Доступ не надано. Щоб грати через підписку, його треба дозволити."
                    if got.get("error") == "access_denied" else "Вхід не завершено. Спробуйте ще раз.")
        issued = got.get("client_id") or self.client_id
        if not issued or issued == NEW_CLIENT or (self.client_id and issued != self.client_id):
            return "OpenAI не завершила реєстрацію гри. Спробуйте ще раз."
        a = self.account
        try:
            r = a.http.post(TOKEN, data={
                "grant_type": "authorization_code", "client_id": issued, "code": got["code"],
                "code_verifier": self.verifier, "redirect_uri": self.redirect, "resource": API})
            if r.status_code != 200:
                return f"OpenAI не прийняла вхід (код {r.status_code}). Спробуйте ще раз."
            tokens = r.json()
            keys = a.http.get(JWKS).raise_for_status().json()["keys"]
            claims = read_id_token(str(tokens["id_token"]), keys, issued, self.nonce, a.now())
            if PLAN_SCOPE not in str(tokens.get("scope") or "").split():
                return "Вхід вдався, але без дозволу витрачати підписку. Увійдіть ще раз і дозвольте його."
            if not tokens.get("refresh_token"):
                return "OpenAI не дала тривалого доступу. Спробуйте ще раз."
            if self.client_id and a.data.get("subject") and claims["sub"] != a.data["subject"]:
                return "Це інший акаунт ChatGPT. Щоб перейти на нього, натисніть «Інший акаунт»."
            a.signed(tokens, issued, claims)
        except httpx.HTTPError:
            return OFFLINE
        except (ValueError, KeyError, TypeError):
            return "Відповідь OpenAI не пройшла перевірку. Спробуйте ще раз."
        return None


def least_effort(efforts: list[str]) -> str:
    """Hidden thinking costs the player's allowance and time; the lines are short."""
    return next((e for e in ("none", "minimal", "low") if e in efforts), "") if efforts else "low"


class ChatGPTProvider:
    """The Responses API on the player's plan: the same interface as the other providers. Nothing here
    ever falls back to a paid service; `spend` only counts the calls."""

    parallel_ok = True
    schemas = False  # not documented for this route

    def __init__(self, account: Account, *, efforts: dict[str, list[str]] | None = None, timeout: float = 120.0,
                 spend: Spend | None = None, client: httpx.Client | None = None, retries: int = 2,
                 backoff: float = 1.0, sleep: Callable[[float], None] = time.sleep) -> None:
        self.account, self.spend = account, spend or Spend()
        self._client = client or httpx.Client(timeout=httpx.Timeout(timeout, connect=10.0))
        self.retries, self.backoff, self._sleep = retries, backoff, sleep
        self._effort = {m: least_effort(e) for m, e in (efforts or {}).items()}

    def _body(self, model: str, messages: Messages) -> dict[str, Any]:
        # system messages are refused on this route, and so are temperature and a length limit
        body: dict[str, Any] = {
            "model": model, "store": False, "stream": True,
            "instructions": "\n\n".join(m["content"] for m in messages if m["role"] == "system"),
            "input": [{"role": m["role"], "content": m["content"]} for m in messages if m["role"] != "system"]}
        if effort := self._effort.get(model, "low"):
            body["reasoning"] = {"effort": effort}
        return body

    def stream(self, model: str, messages: Messages) -> Iterator[str]:
        model = model.removeprefix(PREFIX)
        token, renewed, attempt = self.account.token(), False, 0
        while True:
            began = False
            again: ProviderError
            try:
                with self._client.stream("POST", API + "/responses", json=self._body(model, messages),
                                         headers={"Authorization": f"Bearer {token}"}) as r:
                    if r.status_code != 200:
                        text = r.read().decode("utf-8", "replace")
                        body = _json(text)
                        if r.status_code == 401 and not renewed:
                            token, renewed = self.account.token(token), True
                            continue
                        if (r.status_code == 400 and _param(body).startswith("reasoning")
                                and self._effort.get(model, "low")):
                            self._effort[model] = ""  # this model decides for itself
                            continue
                        again = _refused(r.status_code, text)
                        if isinstance(again, ChatGPTError) or not (
                                r.status_code >= 500 or r.status_code == 429):
                            raise again
                    else:
                        for piece in self._pieces(r):
                            began = True
                            yield piece
                        self.spend.add(None)
                        return
            except ChatGPTError:
                raise
            except _Passing as e:
                again = ProviderError(str(e))
            except httpx.HTTPError as e:
                again = ProviderError(f"ChatGPT: {type(e).__name__}")
            if began or attempt >= self.retries:  # words already given out are not said twice
                raise again
            self._sleep(backoff_delay(attempt, self.backoff))
            attempt += 1

    @staticmethod
    def _pieces(r: httpx.Response) -> Iterator[str]:
        for line in _lines(r):
            if not line.startswith("data:"):
                continue
            ev = _json(line[5:].strip())
            kind = ev.get("type") if isinstance(ev, dict) else None
            if kind == "response.output_text.delta":
                yield str(ev.get("delta") or "")
            elif kind == "response.completed":
                return
            elif kind in ("response.failed", "error"):
                code = _code(ev.get("response")) or _code(ev) or str(ev.get("code") or "")
                if code in TOLD:
                    raise ChatGPTError(TOLD[code], code)
                raise (_Passing if code in PASSING else ProviderError)(f"ChatGPT: {code or 'the answer failed'}")
            elif kind == "response.incomplete":
                raise ProviderError("ChatGPT: the answer was cut short")
        raise _Passing("ChatGPT: the answer broke off")

    def complete(self, model: str, messages: Messages) -> str:
        return "".join(self.stream(model, messages))


class _Passing(ProviderError):
    """Worth another try."""


class Routed:
    """The plan writes, a paid provider does the small cheap work: by the name of the model."""

    parallel_ok = True
    schemas = False

    def __init__(self, plan: ChatGPTProvider, paid: Any) -> None:
        self.plan, self.paid = plan, paid

    def _of(self, model: str) -> Any:
        return self.plan if model.startswith(PREFIX) else self.paid

    def complete(self, model: str, messages: Messages) -> str:
        return str(self._of(model).complete(model, messages))

    def stream(self, model: str, messages: Messages) -> Iterator[str]:
        yield from self._of(model).stream(model, messages)
