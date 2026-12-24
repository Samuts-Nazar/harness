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

from .__main__ import make_game, parse_args  # noqa: E402
from .server import STATIC, create_app, json_object  # noqa: E402

PORT = 8765  # always the same one: the page keeps the palette and the text size per address
KEY = "OPENROUTER_API_KEY"
BUDGETS = (0.25, 0.5, 1.0, 2.0)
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


class Shell:
    """The start screen until a game is chosen, then the game's own app."""

    def __init__(self, folder: Path, *, check: Any = check_key, build: Any = make_game,
                 show: Any = lambda: None) -> None:
        self.folder, self.check, self.build, self.show = folder, check, build, show
        self.game: Any = None
        self.app: Any = None
        self.lock = threading.Lock()
        self.first = Starlette(routes=[
            Route("/", self.page), Route("/app/status", self.status),
            Route("/app/start", self.start, methods=["POST"]),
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

    def budget(self) -> float:
        try:
            got = json.loads((self.folder / "app.json").read_text(encoding="utf-8"))["budget"]
        except (OSError, ValueError, KeyError, TypeError):
            return 1.0
        return got if got in BUDGETS else 1.0

    def campaigns(self, mode: str) -> Path:
        """Trial games stay apart: scripted answers must not end up in a real campaign."""
        root = self.folder / "campaigns"
        return root / "demo" if mode == "demo" else root

    async def page(self, _: Request) -> FileResponse:
        return FileResponse(STATIC / "start.html", headers={"Cache-Control": "no-store"})

    async def status(self, _: Request) -> JSONResponse:
        return JSONResponse({"key": bool(self.key()), "budget": self.budget(),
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
        if mode not in ("live", "demo") or budget not in BUDGETS:
            return JSONResponse({"error": "Незрозумілий запит."}, status_code=400)
        error, about_key = await run_in_threadpool(self.open, mode, str(body.get("key") or ""), float(budget))
        if error:
            return JSONResponse({"error": error, "key": about_key}, status_code=400)
        return JSONResponse({"ok": True})

    def open(self, mode: str, key: str, budget: float) -> tuple[str | None, bool]:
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
                args.append("--live")
            try:
                (self.folder / "app.json").write_text(json.dumps({"budget": budget}), encoding="utf-8")
                self.game = self.build(parse_args(args))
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
