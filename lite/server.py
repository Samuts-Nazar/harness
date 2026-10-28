"""A one-page web server for the lite harness (phone friendly)."""
from __future__ import annotations

from pathlib import Path

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, StreamingResponse
from starlette.routing import Route

from .core import Lite

HERE = Path(__file__).parent


def create_app(lite: Lite) -> Starlette:
    async def index(_: Request):
        return FileResponse(HERE / "index.html")

    async def history(_: Request):
        return JSONResponse(lite.history())

    async def cost(_: Request):
        return JSONResponse(lite.stats)

    async def turn(request: Request):
        text = ((await request.json()).get("text") or "").strip()
        if not text:
            return JSONResponse({"error": "empty"}, status_code=400)
        if lite.busy.locked():
            return JSONResponse({"error": "busy"}, status_code=409)

        def gen():
            try:
                yield from lite.turn(text)
            except Exception as e:  # show the failure in the page instead of a silent hang
                yield f"\n\n[помилка: {e}]"
        return StreamingResponse(gen(), media_type="text/plain; charset=utf-8")

    return Starlette(routes=[Route("/", index), Route("/api/history", history), Route("/api/cost", cost),
                             Route("/api/turn", turn, methods=["POST"])])
