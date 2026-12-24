"""The game as an application: its own window, no browser and no console.

    python -m app.window        (Windows: start.bat, or the installed app)

The window shows the same page as `python -m app`, served on this computer only. A first screen asks
which answers to play with and takes the key. The installed app keeps campaigns, the key and its log
in %LOCALAPPDATA%\\Harness; from the source folder everything stays where `python -m app` has it."""
from __future__ import annotations

import json
import os
import re
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path
from typing import Any

FROZEN = bool(getattr(sys, "frozen", False))


def home() -> Path:
    if os.environ.get("HARNESS_HOME"):
        return Path(os.environ["HARNESS_HOME"])
    if FROZEN:
        return Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "Harness"
    return Path(__file__).resolve().parent.parent


HOME = home()
if FROZEN:  # before the game's modules are imported: they read these once
    HOME.mkdir(parents=True, exist_ok=True)
    os.environ["HARNESS_HOME"] = str(HOME)
    os.environ.setdefault("HARNESS_CACHE_DIR", str(HOME / "cache"))
    os.chdir(HOME)

import httpx  # noqa: E402
import uvicorn  # noqa: E402
from dotenv import dotenv_values, set_key  # noqa: E402
from starlette.applications import Starlette  # noqa: E402
from starlette.concurrency import run_in_threadpool  # noqa: E402
from starlette.requests import Request  # noqa: E402
from starlette.responses import FileResponse, JSONResponse  # noqa: E402
from starlette.routing import Mount, Route  # noqa: E402
from starlette.staticfiles import StaticFiles  # noqa: E402

from harness.chatgpt import Account, Login  # noqa: E402
from harness.providers import ProviderError  # noqa: E402

from .__main__ import make_game, parse_args  # noqa: E402
from .server import STATIC, create_app, json_object  # noqa: E402

PORT = 8765  # always the same one: the page keeps the palette and the text size per address
KEY = "OPENROUTER_API_KEY"
BUDGETS = (0.25, 0.5, 1.0, 2.0)
# who writes the story, first is the default here; prices USD per million tokens, 2026-12-24
WRITERS = (("google/gemma-4-26b-a4b-it", "Gemma 4 26B (MoE)"), ("google/gemma-4-31b-it", "Gemma 4 31B"),
           ("deepseek/deepseek-v4.1-flash-1214", "DeepSeek V4.1 Flash"))
LOCAL = "http://127.0.0.1:8080"  # PolyStrata's own default address
KEY_URL = "https://openrouter.ai/api/v1/auth/key"  # free: says whether the key works


def check_key(key: str) -> str | None:
    """What is wrong with the key, or None. The key itself never gets into a message or a log."""
    try:
        r = httpx.get(KEY_URL, headers={"Authorization": f"Bearer {key}"}, timeout=15)
    except httpx.HTTPError:
        return "Немає зв'язку з OpenRouter. Перевірте інтернет і спробуйте ще раз."
    if r.status_code in (401, 403):
        return "OpenRouter не прийняв цей ключ. Перевірте, чи він скопійований повністю."
    return None if r.status_code == 200 else f"OpenRouter зараз не відповідає (код {r.status_code}). Спробуйте пізніше."


def find_local(address: str) -> tuple[str, str] | str:
    """(chat URL, model) of a local OpenAI-compatible server, or what to tell the player."""
    base = re.sub(r"/v1(/chat/completions)?$", "", address.strip().rstrip("/"))
    if not re.match(r"https?://[^/\s]+$", base):
        return "Адреса має бути такою: http://127.0.0.1:8080"
    try:
        r = httpx.get(base + "/v1/models", timeout=5, trust_env=False)
        r.raise_for_status()
        found = [m for m in r.json()["data"] if m.get("id")]
    except httpx.TransportError:
        return f"За адресою {base} ніхто не відповідає. Запустіть локальну модель і спробуйте ще раз."
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
        return f"За адресою {base} відповідає не сервер моделі."

    def loaded(m: dict[str, Any]) -> bool:
        s = m.get("status")
        return (s.get("value") if isinstance(s, dict) else s) in (None, "loaded")
    found.sort(key=lambda m: not loaded(m))  # a router also lists models that are not running
    if not found:
        return "Сервер працює, але модель у ньому не завантажена."
    return base + "/v1/chat/completions", str(found[0]["id"])


class Shell:
    """The start screen until a game is chosen, then the game's own app."""

    def __init__(self, folder: Path, *, check: Any = check_key, build: Any = make_game, find: Any = find_local,
                 show: Any = lambda: None, account: Account | None = None, browse: Any = webbrowser.open) -> None:
        self.folder, self.check, self.build, self.find, self.show = folder, check, build, find, show
        self.account = account or Account(folder / "chatgpt.json")
        self.browse = browse
        self.login: Login | None = None  # the sign-in now open in the browser
        self.login_error = ""
        self.game: Any = None
        self.app: Any = None
        self.lock = threading.Lock()
        self.first = Starlette(routes=[
            Route("/", self.page), Route("/app/status", self.status),
            Route("/app/start", self.start, methods=["POST"]),
            Route("/app/chatgpt", self.chatgpt, methods=["POST"]),
            Route("/app/show", self.raise_window, methods=["POST"]),
            Mount("/static", StaticFiles(directory=STATIC))])

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] == "lifespan":
            await receive()
            await send({"type": "lifespan.startup.complete"})
            await receive()
            if self.game is not None:
                await run_in_threadpool(self.game.close)  # the last turn's facts are written
            await send({"type": "lifespan.shutdown.complete"})
            return
        own = scope["type"] == "http" and scope["path"].startswith("/app/")
        await (self.first if own or self.app is None else self.app)(scope, receive, send)

    # -- the settings: the key in .env, the rest in app.json
    def key(self) -> str:
        return os.environ.get(KEY) or dotenv_values(self.folder / ".env").get(KEY) or ""

    def saved(self) -> dict[str, Any]:
        try:
            got = json.loads((self.folder / "app.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            got = None
        got = got if isinstance(got, dict) else {}
        return {"budget": got["budget"] if got.get("budget") in BUDGETS else 1.0,
                "writer": got["writer"] if got.get("writer") in dict(WRITERS) else WRITERS[0][0],
                "local": str(got.get("local") or LOCAL), "plan": str(got.get("plan") or "")}

    def campaigns(self, mode: str) -> Path:
        """Trial games stay apart: scripted answers must not end up in a real campaign."""
        root = self.folder / "campaigns"
        return root / "demo" if mode == "demo" else root

    async def page(self, _: Request) -> FileResponse:
        return FileResponse(STATIC / "start.html", headers={"Cache-Control": "no-store"})

    async def status(self, _: Request) -> JSONResponse:
        return JSONResponse({"key": bool(self.key()), **self.saved(), "writers": WRITERS,
                             "chatgpt": self.account.signed_in,
                             **{m: (self.campaigns(m) / "current.txt").exists() for m in ("live", "demo")}})

    async def raise_window(self, request: Request) -> JSONResponse:
        if request.headers.get("x-harness") != "1":
            return JSONResponse({}, status_code=403)
        await run_in_threadpool(self.show)
        return JSONResponse({"harness": True})

    async def start(self, request: Request) -> JSONResponse:
        # another site open in a browser cannot send this header without asking first
        if request.headers.get("x-harness") != "1":
            return JSONResponse({"error": "Запит не з вікна гри."}, status_code=403)
        body = await json_object(request) or {}
        mode, budget = body.get("mode"), body.get("budget")
        writer = body.get("writer") or WRITERS[0][0]
        if mode not in ("live", "local", "demo", "chatgpt") or budget not in BUDGETS or writer not in dict(WRITERS):
            return JSONResponse({"error": "Незрозумілий запит."}, status_code=400)
        error, about_key = await run_in_threadpool(self.open, mode, str(body.get("key") or ""), float(budget),
                                                   writer, str(body.get("local") or LOCAL), str(body.get("plan") or ""))
        if error:
            return JSONResponse({"error": error, "key": about_key}, status_code=400)
        return JSONResponse({"ok": True})

    async def chatgpt(self, request: Request) -> JSONResponse:
        """The ChatGPT account: login (`fresh`: another account), cancel, out, models; else how it stands."""
        if request.headers.get("x-harness") != "1":
            return JSONResponse({"error": "Запит не з вікна гри."}, status_code=403)
        body = await json_object(request) or {}
        return JSONResponse(await run_in_threadpool(self.account_do, body.get("do"), bool(body.get("fresh"))))

    def account_do(self, do: Any, fresh: bool = False) -> dict[str, Any]:
        out: dict[str, Any] = {}
        if do == "login":
            self.account_do("cancel")
            self.login_error = ""
            login = self.login = Login(self.account, fresh=fresh)
            threading.Thread(target=self.finish, args=(login,), daemon=True).start()
            if not self.browse(login.url):
                self.account_do("cancel")
                self.login_error = "Не вдалося відкрити браузер."
        elif do == "cancel" and self.login is not None:
            login, self.login = self.login, None
            login.cancel()
        elif do == "out" and not self.account.sign_out():
            out["note"] = ("Вхід із цього комп'ютера прибрано, але OpenAI цього не підтвердила. "
                           "За потреби відключіть гру в налаштуваннях ChatGPT.")
        elif do == "models" and self.account.signed_in:
            try:
                out["models"] = [[m["slug"], m["name"]] for m in self.account.models()]
            except ProviderError as e:
                self.login_error = getattr(e, "told", "") or "ChatGPT зараз не відповідає. Спробуйте пізніше."
        out.update(waiting=self.login is not None, signed=self.account.signed_in, email=self.account.email,
                   known=bool(self.account.data.get("client_id")), error=self.login_error)
        self.login_error = ""
        return out

    def finish(self, login: Login) -> None:
        wrong = login.wait()
        if self.login is login:  # not cancelled meanwhile
            self.login_error, self.login = wrong or "", None

    def open(self, mode: str, key: str, budget: float, writer: str, local: str,
             plan: str = "") -> tuple[str | None, bool]:
        """(what went wrong or None, whether it is about the key)"""
        with self.lock:
            if self.app is not None:
                return None, False
            args = ["--campaigns", str(self.campaigns(mode)), "--budget", str(budget)]
            if mode == "live":
                fresh, key = bool(key), key or self.key()
                if not re.fullmatch(r"[A-Za-z0-9_\-]{10,}", key):
                    return "Це не схоже на ключ OpenRouter: він починається з sk-or-.", True
                if wrong := self.check(key):
                    return wrong, "ключ" in wrong
                if fresh:
                    set_key(self.folder / ".env", KEY, key, encoding="utf-8")
                os.environ[KEY] = key
                args += ["--live", "--writer", writer]
            elif mode == "local":
                got = self.find(local)
                if isinstance(got, str):
                    return got, False
                args += ["--local", "--local-url", got[0], "--local-model", got[1]]
            elif mode == "chatgpt":
                if not self.account.signed_in:
                    return "Спершу увійдіть у ChatGPT.", False
                key = self.key()  # it pays for the small checks; a bad one leaves them to the plan
                os.environ[KEY] = key if key and not self.check(key) else ""
                args += ["--chatgpt", "--writer", plan]
            try:
                (self.folder / "app.json").write_text(json.dumps(
                    {"budget": budget, "writer": writer, "local": local, "plan": plan}), encoding="utf-8")
                a = parse_args(args)
                a.account = self.account
                self.game = self.build(a)
            except SystemExit as e:  # a readable message: a damaged save
                return str(e), False
            except Exception as e:  # noqa: BLE001 - the window must say something
                print(f"start failed: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
                return f"Гру не вдалося відкрити ({type(e).__name__}). Подробиці у файлі {self.folder / 'app.log'}.", False
            self.app = create_app(self.game)
            return None, False


def message(text: str) -> None:
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, text, "Harness", 0x40)
    else:
        print(text)


def already_open(port: int) -> bool:
    """True when the game is open: its window comes to the front instead of a second engine
    writing the same campaign."""
    try:
        r = httpx.post(f"http://127.0.0.1:{port}/app/show", headers={"X-Harness": "1"}, timeout=5, trust_env=False)
        return bool(r.json().get("harness"))
    except (httpx.HTTPError, ValueError, AttributeError):
        return False


def small_screen() -> bool:
    """True when a 1200 x 820 window does not fit: it opens maximized, or the field would be hidden."""
    if sys.platform != "win32":
        return False
    import ctypes
    user = ctypes.windll.user32
    scale = user.GetDpiForSystem() / 96  # 1 for a process that Windows itself scales
    return bool(user.GetSystemMetrics(0) / scale < 1240 or user.GetSystemMetrics(1) / scale < 900)


def listen(port: int) -> socket.socket:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    if sys.platform == "win32":
        s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    else:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("127.0.0.1", port))
    return s


def main() -> None:
    if sys.stdout is None or sys.stderr is None:  # a windowed program has no console
        sys.stdout = sys.stderr = open(HOME / "app.log", "w", encoding="utf-8", errors="replace", buffering=1)
    port = int(os.environ.get("HARNESS_PORT") or PORT)
    try:
        sock = listen(port)
    except OSError:
        if not already_open(port):
            message(f"Порт {port} зайнятий іншою програмою (можливо, гра вже запущена в браузері). "
                    "Закрийте її та відкрийте гру ще раз.")
        return

    import webview

    shell = Shell(HOME)
    server = uvicorn.Server(uvicorn.Config(shell, log_level="warning", timeout_graceful_shutdown=2))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    while thread.is_alive() and not server.started:
        time.sleep(0.02)

    window = webview.create_window("Harness", f"http://127.0.0.1:{port}/", width=1200, height=820,
                                   min_size=(380, 560), background_color="#1c1916", text_select=True,
                                   maximized=small_screen())

    def show() -> None:
        window.restore()
        window.show()
    shell.show = show
    if port_for_tools := os.environ.get("HARNESS_DEBUG_PORT"):  # packaging/smoke.py drives the window
        webview.settings["REMOTE_DEBUGGING_PORT"] = int(port_for_tools)
    try:
        # the storage keeps the palette and the text size between runs
        webview.start(gui="edgechromium" if sys.platform == "win32" else None, private_mode=False,
                      storage_path=str(HOME / ("webview" if FROZEN else ".cache/webview")))
    except Exception as e:  # noqa: BLE001 - no WebView2 on an old Windows 10
        print(f"window failed: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
        message("Вікно не відкрилося. Найімовірніше, бракує Microsoft Edge WebView2 Runtime: "
                "встановіть його з сайту Microsoft і відкрийте гру ще раз.")
    server.should_exit = True
    thread.join(30)  # a running turn stops and the last facts are saved


if __name__ == "__main__":
    main()
