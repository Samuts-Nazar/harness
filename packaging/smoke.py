"""Drives the installed app on Windows the way a player does (CI): python packaging/smoke.py <Harness.exe> <out>"""
import os
import subprocess
import sys
import time
from pathlib import Path

from PIL import ImageGrab
from playwright.sync_api import sync_playwright

exe, out = sys.argv[1], Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
env = {**os.environ, "HARNESS_DEBUG_PORT": "9222"}


def attach(p):
    why = None
    for _ in range(80):
        try:
            b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
            page = next(pg for c in b.contexts for pg in c.pages if ":8765" in pg.url)
            page.set_default_timeout(15000)
            return page
        except Exception as e:  # noqa: BLE001 - not up yet
            why = e
            time.sleep(0.5)
    ImageGrab.grab().save(out / "0-failed.png")
    raise SystemExit(f"the window did not open: {why!r}")


def close(proc):
    subprocess.run(["taskkill", "/PID", str(proc.pid)], check=True)  # as the cross in the corner
    assert proc.wait(40) == 0, proc.returncode


with sync_playwright() as p:
    app = subprocess.Popen([exe], env=env)
    page = attach(p)
    page.wait_for_selector("#demo")
    time.sleep(1)
    ImageGrab.grab().save(out / "1-start.png")
    fits = page.evaluate("[screenX + innerWidth, screenY + innerHeight, screen.availWidth, screen.availHeight]")
    assert fits[0] <= fits[2] + 8 and fits[1] <= fits[3] + 8, f"the window goes off the screen: {fits}"
    page.click("#demo")
    page.wait_for_selector("body[data-phase=idle]", state="attached")
    page.fill("#input", "Що сталося на млині?")
    page.click("#btnSend")
    page.wait_for_selector(".npc, .line, [data-tok]", state="attached")
    time.sleep(8)
    page.evaluate("setTheme('parchment'); store('theme', 'parchment')")
    time.sleep(1)
    ImageGrab.grab().save(out / "2-game.png")
    again = subprocess.run([exe], env=env, timeout=30)
    assert again.returncode == 0 and app.poll() is None, "a second start shows the first window"
    close(app)

    app = subprocess.Popen([exe], env=env)
    page = attach(p)
    page.wait_for_function("document.getElementById('demoName').textContent.includes('Продовжити')")
    page.click("#demo")
    page.wait_for_selector("body[data-phase=idle]", state="attached")
    page.wait_for_function("document.body.innerText.includes('Що сталося на млині?')")
    assert page.evaluate("document.documentElement.dataset.theme") == "parchment", "the palette is kept"
    time.sleep(1)
    ImageGrab.grab().save(out / "3-again.png")
    close(app)
print("OK: start screen, a turn, second start, close, saved game and palette after a restart")
