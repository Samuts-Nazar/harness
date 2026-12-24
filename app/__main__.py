"""Run the app in a browser (in its own window: python -m app.window):  python -m app [--live | --local] [--host 0.0.0.0] [--port 8765]

--local plays every role on a local llama.cpp server (start it first: docs/local-llm.md); no key,
no network, no cost:  python -m app --local [--local-url URL] [--local-model NAME]"""
from __future__ import annotations

import argparse
import os
import socket
import sys
import threading
import webbrowser
from pathlib import Path

import uvicorn

from harness.chatgpt import Account
from harness.db import UnreadableCampaign
from harness.providers import LOCAL_URL

from . import campaigns
from .campaigns import CAMPAIGNS, open_campaign
from .game import Game
from .server import create_app
from .stacks import LOCAL_MODEL, LOCAL_TIMEOUT_S, chatgpt_stack, fake_stack, live_stack, local_stack


def lan_address() -> str:
    """This computer's address in the home network, for the phone. Nothing is sent: connecting a
    UDP socket only makes the system choose the network card."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.168.255.255", 9))
            return str(s.getsockname()[0])
    except OSError:
        return "<IP-ноутбука>"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(prog="python -m app", description=__doc__)
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--live", action="store_true", help="real cheap models over OpenRouter (costs money)")
    mode.add_argument("--local", action="store_true",
                      help="every role on a local OpenAI-compatible server (docs/local-llm.md)")
    mode.add_argument("--chatgpt", action="store_true",
                      help="your ChatGPT plan writes the story (sign in once in the window: python -m app.window)")
    ap.add_argument("--local-url", default=LOCAL_URL, help=f"chat completions URL (default {LOCAL_URL})")
    ap.add_argument("--local-model", default=LOCAL_MODEL,
                    help=f"model name the server answers to (default {LOCAL_MODEL})")
    ap.add_argument("--local-timeout", type=float, default=None,
                    help=f"seconds to wait for one local answer (default {LOCAL_TIMEOUT_S:g})")
    ap.add_argument("--host", default="127.0.0.1", help="0.0.0.0 to reach it from the phone over the LAN")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--open", action="store_true", help="open the page in this computer's browser")
    ap.add_argument("--pace", type=float, default=0.25, help="seconds per streamed word")
    ap.add_argument("--campaigns", default=None, help="folder of saved campaigns (default: campaigns/)")
    ap.add_argument("--campaign", choices=("vizima", "inn"), default="vizima",
                    help="vizima: the book's Vizima, situation A, the demon without limits (default); "
                         "inn: the old inn scene with Ragnar")
    ap.add_argument("--canon", default=None, help="canon store for vizima (default: "
                    "$HARNESS_CANON_DB or campaigns/canon/pilot_v3.db; none: no canon)")
    ap.add_argument("--dialogue", choices=("living", "classic"), default="living",
                    help="living: multi-line NPC exchanges, optional narration (default); "
                         "classic: the old director (for A/B generation)")
    ap.add_argument("--writer", default=None, help="with --live or --chatgpt: the model that writes the "
                    "narration and the characters (default: harness/policy.py; the plan's first)")
    ap.add_argument("--budget", type=float, default=1.0, help="USD cap for a live session")
    a = ap.parse_args(argv)
    if not a.local and (a.local_url != LOCAL_URL or a.local_model != LOCAL_MODEL
                        or a.local_timeout is not None):
        ap.error("--local-url, --local-model and --local-timeout need --local")
    a.account = None  # the window gives its own open one
    return a


def account_file() -> Path:
    """Where the ChatGPT sign-in is kept: the folder of the window app."""
    return Path(os.environ.get("HARNESS_HOME") or Path(__file__).resolve().parent.parent) / "chatgpt.json"


def make_stack(a: argparse.Namespace) -> campaigns.Stack:
    if a.chatgpt:
        return chatgpt_stack(a.account or Account(account_file()), a.budget, a.writer)
    if a.local:
        return local_stack(a.local_url, a.local_model, timeout=a.local_timeout or LOCAL_TIMEOUT_S)
    return live_stack(a.budget, a.writer) if a.live else fake_stack()


def make_game(a: argparse.Namespace) -> Game:
    """The game these arguments ask for (also used by the window: app/window.py)."""
    campaigns.DIALOGUE = a.dialogue  # read when a campaign is opened
    stack = make_stack(a)
    root = a.campaigns or CAMPAIGNS
    if a.campaign == "vizima":
        from .vizima import open_vizima
        opener = lambda new: open_vizima(stack, root=root, new=new, canon_db=a.canon)  # noqa: E731
    else:
        opener = lambda new: open_campaign(stack, root=root, new=new)  # noqa: E731
    from . import newgame
    # a campaign started from a game package ("Нова гра з файлу") continues as such after a restart
    try:
        return Game(newgame.opener(stack, root=root, fallback=opener, canon_db=a.canon),
                    pace=a.pace,
                    open_package=lambda pkg: newgame.open_package(stack, pkg, root=root,
                                                                  canon_db=a.canon))
    except UnreadableCampaign as e:
        raise SystemExit(
            f"Збережену гру не вдалося відкрити: файл пошкоджений або неповний.\n  {e}\n"
            "Файл не змінено. Поверніть його з резервної копії або почніть нову гру: заберіть "
            f"{Path(root) / 'current.txt'} (стара гра лишиться у своїй теці) чи вкажіть іншу "
            "теку через --campaigns.") from None


def main(argv: list[str] | None = None) -> None:
    a = parse_args(argv)
    for out in (sys.stdout, sys.stderr):  # a console without Ukrainian letters must not stop the game
        if hasattr(out, "reconfigure"):
            out.reconfigure(errors="replace")

    game = make_game(a)
    label = ("LIVE (spends money, cap $%.2f)" % a.budget if a.live else
             "ChatGPT plan" if a.chatgpt else
             f"LOCAL ({a.local_model} at {a.local_url})" if a.local else "offline fake")
    print(f"[mode: {label}]")
    here = "127.0.0.1" if a.host == "0.0.0.0" else a.host
    print(f"open http://{here}:{a.port}/")
    if a.host == "0.0.0.0":
        print(f"phone (same Wi-Fi): http://{lan_address()}:{a.port}/")
    if a.open:
        opener_timer = threading.Timer(1.0, webbrowser.open, (f"http://{here}:{a.port}/",))
        opener_timer.daemon = True
        opener_timer.start()
    # an open page holds its event stream for ever: a stop does not wait for it
    uvicorn.run(create_app(game), host=a.host, port=a.port, log_level="warning",
                timeout_graceful_shutdown=2)


if __name__ == "__main__":
    main()
