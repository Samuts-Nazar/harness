"""Playwright check of the menu and the sheets: touch, keyboard, reduced motion (phone and laptop).

The menu grows out of its corner button, a card of it opens into the sheet, and every step can be
turned round half way. Three independent browser contexts against the offline fake app; ~15 s.

    python app/tests/ui_motion_check.py        (CHROMIUM=/path/to/chrome when Playwright has none)
"""
from __future__ import annotations

import os
import pathlib
import socket
import sys
import tempfile
import threading
import time

import uvicorn
from playwright.sync_api import Page, sync_playwright

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from app.campaigns import open_campaign  # noqa: E402
from app.game import Game  # noqa: E402
from app.server import create_app  # noqa: E402
from app.stacks import fake_stack  # noqa: E402

RECT = "(s) => { const r = document.querySelector(s).getBoundingClientRect(); " \
       "return [r.left, r.top, r.right, r.bottom].map(Math.round) }"
FOCUS = "() => document.activeElement.id || document.activeElement.dataset.open || document.activeElement.className"
CLOSED = "() => !document.getElementById('drawer').open"


def serve() -> tuple[str, uvicorn.Server]:
    stack, root = fake_stack(), tempfile.mkdtemp()
    game = Game(lambda new: open_campaign(stack, root=root, new=new), pace=0.01)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(create_app(game), host="127.0.0.1", port=port, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.05)
    return f"http://127.0.0.1:{port}/", server


def ready(page: Page, url: str) -> None:
    page.set_default_timeout(8000)
    page.goto(url)
    page.wait_for_selector("body[data-phase=idle]", state="attached")
    page.wait_for_selector(".intro")


def swipe(cdp, x: float, y0: float, y1: float, *, steps: int = 6, ms: int = 16, end: str = "touchEnd") -> None:
    """A real touch drag through the browser's input pipeline."""
    pt = lambda y: [{"x": x, "y": y, "id": 1}]  # noqa: E731
    cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": pt(y0)})
    for i in range(1, steps + 1):
        cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": pt(y0 + (y1 - y0) * i / steps)})
        time.sleep(ms / 1000)
    cdp.send("Input.dispatchTouchEvent", {"type": end, "touchPoints": []})


def touch(page: Page, cdp) -> None:
    btn = page.evaluate(RECT, "#btnMenu")
    page.tap("#btnMenu")
    page.wait_for_timeout(500)
    stack = page.evaluate(RECT, "#stack")
    assert abs(stack[2] - btn[2]) <= 1 and abs(stack[3] - btn[3]) <= 1, f"the corner moved: {btn} {stack}"
    for s in (".card", ".tile"):
        for b in page.locator(s).all():
            box = b.bounding_box()
            assert box["width"] >= 44 and box["height"] >= 44, (s, box)

    # the sheet starts as the pressed card (the same edges), its foot stays where it was
    card = page.evaluate(RECT, "[data-open=people]")
    page.tap("[data-open=people]")
    got = page.evaluate("""() => { const s = document.getElementById('psheet'), r = s.getBoundingClientRect();
        const v = (k) => parseFloat(s.style.getPropertyValue(k));
        return [r.left + v('--cl'), r.top + v('--ct'), r.right - v('--cr'), r.bottom - v('--cb')].map(Math.round) }""")
    card[1] = max(card[1], page.evaluate(RECT, "#psheet")[1])  # a sheet shorter than the card's place starts at its own top
    assert all(abs(a - b) <= 2 for a, b in zip(got, card)), f"starts at the card: {got} {card}"
    page.wait_for_timeout(450)
    assert page.evaluate("getComputedStyle(psheet).clipPath").startswith("inset(0px round"), "settled open"
    foot = page.evaluate(RECT, "#psheet")[3]

    def grip():
        r = page.evaluate(RECT, "#psheetGrip")
        return (r[0] + r[2]) / 2, (r[1] + r[3]) / 2
    # a short slow pull is taken back, a cancelled touch too, a long pull closes
    x, y = grip()
    swipe(cdp, x, y, y + 60, steps=8, ms=40)
    page.wait_for_timeout(350)
    assert page.evaluate("pop.open") and page.evaluate(RECT, "#psheet")[3] == foot, "a short pull goes back"
    swipe(cdp, x, y, y + 200, end="touchCancel")
    page.wait_for_timeout(350)
    assert page.evaluate("pop.open") and page.evaluate(RECT, "#psheet")[3] == foot, "a cancelled pull goes back"
    swipe(cdp, x, y, y + 200)
    page.wait_for_function(CLOSED)
    assert page.evaluate(FOCUS) == "btnMenu", "focus is back on the opener"

    # turned round half way: open, card, back, close, open again without waiting
    page.evaluate("""() => { btnMenu.click(); document.querySelector('[data-open=me]').click(); psheetBack.click();
        drawerClose.click(); btnMenu.click(); document.querySelector('[data-open=text]').click(); }""")
    page.wait_for_timeout(700)
    assert page.evaluate("[pop.open, pop.className, psheet.dataset.sec, stack.inert, psheet.inert]") == \
        [True, "pop on deep", "text", True, False], "the last tap wins"
    page.tap("#sizes [data-size=xl]")
    assert page.evaluate("getComputedStyle(feed).fontSize") == "24px"
    page.tap("#sizes [data-size=m]")
    page.touchscreen.tap(20, 20)  # outside
    page.wait_for_function(CLOSED)
    assert not page.evaluate("document.elementFromPoint(300, 600).closest('#drawer')"), "nothing left over the page"

    # straight from the page: the place, then a person by name
    page.tap("#btnWhere")
    page.wait_for_timeout(450)
    assert page.is_visible("#placesNone") and not page.is_visible("#psheetBack")
    page.tap("#psheetClose")
    page.wait_for_function(CLOSED)
    page.locator("#legend .lg").first.tap()
    page.wait_for_selector(".person-h[aria-expanded=true]")
    page.tap("#psheetClose")
    page.wait_for_function(CLOSED)

    # a deed: the marks go round the text and come off again
    page.fill("#input", "киваю")
    page.tap("#btnAction")
    assert page.input_value("#input") == "*киваю*"
    page.tap("#btnAction")
    assert page.input_value("#input") == "киваю"
    page.fill("#input", "*киваю* Добрий вечір.")
    page.tap("#btnSend")
    page.wait_for_selector(".me .said")
    assert page.inner_text(".me").replace("\n", " ") == "киваю Добрий вечір."
    page.wait_for_selector("body[data-phase=idle]", state="attached", timeout=20000)

    # the line menu: a held finger opens it, a pull puts it away
    b = page.locator("p[data-line=say], .narr").last.bounding_box()
    cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": b["x"] + 40, "y": b["y"] + 12}]})
    page.wait_for_selector("#sheet[open]", state="attached")
    cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
    page.wait_for_timeout(450)
    assert page.evaluate("sheet.open"), "letting go keeps it"
    r = page.evaluate(RECT, "#sheetGrip")
    swipe(cdp, (r[0] + r[2]) / 2, r[1] + 20, r[1] + 220)
    page.wait_for_function("() => !document.getElementById('sheet').open")


def palettes(page: Page) -> None:
    ink = "getComputedStyle(document.querySelector('#legend .lg')).color"
    page.click("#btnMenu")
    page.click("[data-open=text]")
    dark = page.evaluate(ink)
    page.click("[data-pick=parchment]")
    assert page.evaluate(ink) != dark, "a light page has darker inks"
    page.reload()
    page.wait_for_selector("#legend .lg")
    assert page.evaluate("root.dataset.theme") == "parchment", "the choice survives a reload"
    got = page.evaluate("""() => { setTheme('auto');
        return ['12:00', '19:00', '23:30', '06:00'].map((h) => (setClock('день 1 · ' + h), root.dataset.theme)) }""")
    assert got == ["parchment", "evening", "night", "evening"], got


def keyboard(page: Page) -> None:
    press = page.keyboard.press
    page.focus("#btnMenu")
    press("Enter")
    assert page.evaluate(FOCUS) == "me", "focus goes to the first card"
    press("Tab")
    press("Enter")
    assert page.evaluate(FOCUS) == "psheetHead"
    for _ in range(12):  # Tab stays inside the open sheet (the browser's own bar aside)
        press("Tab")
        assert page.evaluate("document.activeElement === document.body || !!document.activeElement.closest('#psheet')"), \
            page.evaluate(FOCUS)
    page.focus("#psheetHead")
    press("Escape")
    assert page.evaluate(FOCUS) == "people", "back to the card it came from"
    press("Escape")
    page.wait_for_function(CLOSED)
    assert page.evaluate(FOCUS) == "btnMenu"

    # the story is one Tab stop; arrows walk the lines, Enter opens the line menu, Escape comes back
    assert page.locator("#feed [data-line][tabindex='0']").count() == 1
    page.locator("#feed [data-line][tabindex='0']").focus()
    last = page.evaluate("lines().indexOf(document.activeElement)")
    press("ArrowUp")
    assert page.evaluate("lines().indexOf(document.activeElement)") < last
    press("Enter")
    page.wait_for_selector("#sheet[open]", state="attached")
    press("Escape")
    page.wait_for_function("() => !document.getElementById('sheet').open")
    assert page.evaluate("!!document.activeElement.dataset.line"), "focus is back on the line"
    press("/")
    assert page.evaluate(FOCUS) == "input" and page.input_value("#input") == ""


def calm(page: Page) -> None:
    """Reduced motion: every state is reached at once; nothing runs."""
    running = "document.getAnimations({subtree: true}).filter(a => a.playState === 'running').length"
    page.click("#btnMenu")
    assert page.evaluate("getComputedStyle(document.querySelector('.card')).opacity") == "1"
    page.click("[data-open=me]")
    assert page.evaluate("[getComputedStyle(psheet).opacity, getComputedStyle(psheet).clipPath]") == \
        ["1", "inset(0px round 20px)"]
    assert page.evaluate(running) == 0, page.evaluate("document.getAnimations().map(a => a.animationName || a.transitionProperty)")
    page.click("#psheetClose")
    assert page.evaluate("pop.open") is False, "closed at once"
    page.locator("#feed [data-line]").last.click(button="right")
    if page.evaluate("sheet.open"):
        assert page.evaluate(running) == 0


def laptop(page: Page) -> None:
    assert page.is_visible("#side #chips") and page.is_visible("#side #people") and not page.is_visible("#btnMenu")
    page.locator("#legend .lg").first.click()
    page.wait_for_selector("#side .person-h[aria-expanded=true]")
    assert not page.evaluate("pop.open"), "no menu over the page: the panel is already there"
    page.locator("p[data-line=say], .narr").last.click(button="right", position={"x": 60, "y": 12})
    page.wait_for_timeout(200)
    r = page.evaluate(RECT, "#sheet")
    assert r[0] >= 0 and r[1] >= 0 and r[2] <= 1280 and r[3] <= 800, r
    page.keyboard.press("Escape")
    page.set_viewport_size({"width": 700, "height": 800})  # the window is made narrow: the same sections move
    page.click("#btnMenu")
    page.click("[data-open=people]")
    page.wait_for_selector("#psheet .person")


def main() -> None:
    url, server = serve()
    errors: list[str] = []
    phone = {"viewport": {"width": 390, "height": 844}, "is_mobile": True, "has_touch": True, "locale": "uk-UA"}
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("CHROMIUM") or None)
        for name, opts, check in (("touch", phone, touch), ("palettes", phone, palettes), ("keyboard", {"viewport": {"width": 390, "height": 844}}, keyboard),
                                  ("reduced motion", {**phone, "reduced_motion": "reduce"}, calm),
                                  ("laptop", {"viewport": {"width": 1280, "height": 800}}, laptop)):
            ctx = browser.new_context(**opts)
            page = ctx.new_page()
            page.on("pageerror", lambda e: errors.append(str(e)))
            ready(page, url)
            t = time.time()
            check(page, ctx.new_cdp_session(page)) if check is touch else check(page)
            print(f"ok {name} ({time.time() - t:.1f} s)")
            ctx.close()
        browser.close()
    server.should_exit = True
    assert not errors, errors


if __name__ == "__main__":
    main()
