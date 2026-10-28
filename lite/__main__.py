"""Lite harness.  nix develop --command python -m lite --character ~/file.yaml [--local] [--folder DIR]

Hosted by default (OpenRouter, cheap models); --local uses the local llama.cpp server (docs/local-llm.md)."""
from __future__ import annotations

import argparse
import os
from pathlib import Path

import uvicorn

from .core import Lite, character_card
from .server import create_app

HOSTED = {"decider": "deepseek/deepseek-v4.1-flash-1017", "narrator": "xiaomi/mimo-v2.6-pro",
          "recorder": "deepseek/deepseek-v4.1-flash-1017"}


def main() -> None:
    ap = argparse.ArgumentParser(prog="python -m lite", description=__doc__)
    ap.add_argument("--character", required=True, help="the player's YAML file (a game package)")
    ap.add_argument("--folder", default="lite/sessions/default", help="where the session is kept")
    ap.add_argument("--local", action="store_true", help="use the local server instead of OpenRouter")
    ap.add_argument("--local-url", default="http://127.0.0.1:8090/v1/chat/completions")
    ap.add_argument("--local-model", default="gemma-local")
    ap.add_argument("--budget", type=float, default=0.5, help="USD cap (hosted)")
    ap.add_argument("--narrator", help="override the narrator model (hosted)")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8766)
    a = ap.parse_args()
    if a.local:
        from harness.providers import LocalProvider
        provider = LocalProvider(a.local_url, timeout=300.0)
        models = {k: a.local_model for k in HOSTED}
    else:
        from dotenv import load_dotenv
        from harness.policy import Spend
        from harness.providers import OpenRouterProvider
        load_dotenv()
        if not os.environ.get("OPENROUTER_API_KEY"):
            load_dotenv(Path(__file__).resolve().parents[1] / ".env")
        key = os.environ.get("OPENROUTER_API_KEY")
        if not key:
            raise SystemExit("hosted mode needs OPENROUTER_API_KEY in .env (or use --local)")
        provider = OpenRouterProvider(key, spend=Spend(a.budget))
        models = dict(HOSTED, **({"narrator": a.narrator} if a.narrator else {}))
    lite = Lite(Path(a.folder), character_card(Path(a.character).expanduser()), provider, models)
    print(f"lite on http://{a.host}:{a.port}/  models: {models}")
    uvicorn.run(create_app(lite), host=a.host, port=a.port, log_level="warning")


if __name__ == "__main__":
    main()
