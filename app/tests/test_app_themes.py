"""Every palette of the page is readable: text, notes, the accent and the characters' inks."""
import re
from pathlib import Path

import pytest

from app.inks import PALETTE
from app.tests.test_app_cast import _contrast

STATIC = Path(__file__).resolve().parents[1] / "static"
JS = (STATIC / "app.js").read_text(encoding="utf-8")
BLOCKS = dict(re.findall(r'\[data-theme="(\w+)"\] \{([^}]*)\}', (STATIC / "themes.css").read_text(encoding="utf-8")))
ROOT = re.search(r":root \{(.*?)\n\}", (STATIC / "style.css").read_text(encoding="utf-8"), re.S).group(1)  # type: ignore[union-attr]
VAR = re.compile(r"--([a-z0-9]+):\s*(#[0-9a-f]{6})")
LIGHT_INKS = re.findall(r"#[0-9a-f]{6}", re.search(r"LIGHT_INKS = \[(.*?)\]", JS).group(1))  # type: ignore[union-attr]


def test_the_menu_offers_every_palette():
    names = re.search(r"const THEMES = \[(.*?)\];", JS).group(1)  # type: ignore[union-attr]
    assert set(re.findall(r'\["(\w+)"', names)) == set(BLOCKS) and len(LIGHT_INKS) == len(PALETTE)


@pytest.mark.parametrize("name", sorted(BLOCKS))
def test_palette_contrast(name):
    base, own = dict(VAR.findall(ROOT)), dict(VAR.findall(BLOCKS[name]))
    if name == "evening":  # its button in the menu shows the same colours as :root
        assert all(base[k] == v for k, v in own.items())
    else:
        assert set(own) == {k for k in base}, "a palette sets every colour"
    v = {**base, **own}
    light = "color-scheme: light" in BLOCKS[name]
    pairs = [(t, bg) for t in ("ink", "soft", "muted", "you") for bg in ("paper", "paper2", "side")]
    pairs += [("ink", "paper3"), ("soft", "paper3"), ("onyou", "you"), ("onyou", "you2"), ("danger", "paper"),
              ("onalert", "alert"), ("onleaf", "leaf"), ("leafnote", "leaf")]
    low = {p: round(_contrast(v[p[0]], v[p[1]]), 2) for p in pairs if _contrast(v[p[0]], v[p[1]]) < 4.5}
    for ink in LIGHT_INKS if light else PALETTE:
        for bg in ("paper", "paper2", "paper3", "side"):
            c = _contrast(ink, v[bg])
            if c < 4.5:
                low[(ink, bg)] = round(c, 2)
    assert not low, low
