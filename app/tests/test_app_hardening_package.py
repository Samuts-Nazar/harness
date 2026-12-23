"""Odd but readable game packages: a message or a working game, never a crash or a leak
(hardening)."""
from __future__ import annotations

import tempfile

import pytest
from starlette.testclient import TestClient

from app import newgame
from app.game import Game
from app.server import create_app
from app.stacks import fake_stack
from app.tests.test_app import _no_local_character_file  # noqa: F401 - autouse fixture

BASE = "version: 1\nworld: witcher\nplayer:\n  name: Ярина\n  description: мандрівниця\n"


def start(text: str) -> Game:
    camp = newgame.open_package(fake_stack(), newgame.parse(text),
                                root=tempfile.mkdtemp(prefix="harness-pkg-"))
    return Game(lambda new: camp, pace=0)


def issues(text: str) -> list[str]:
    with pytest.raises(newgame.PackageError) as e:
        newgame.parse(text)
    return [i.field for i in e.value.issues]


@pytest.mark.parametrize("start_block", ["", "start:\n  canon: foltest_court\n"])
def test_a_person_given_only_by_name_is_not_named_to_a_stranger(start_block):
    start_block = start_block or "start:\n  place: ринок\n"
    if "canon" in start_block:
        start_block = f"start:\n  canon: {next(iter(newgame.start_points()))}\n"
    g = start(BASE + start_block + "  who_is_here:\n    - name: Бруно\n")
    labels = [c["label"] for c in g.cast()]
    assert labels and not any("Бруно" in x for x in labels), labels
    assert "Бруно" in [p.name for p in g.camp.engine.profiles.values()]


@pytest.mark.parametrize("people", [
    "    - name: Бруно\n      role: коваль\n    - name: бруно\n      role: швець\n",
    "    - name: ярина\n      role: коваль\n",
])
def test_the_same_name_twice_is_a_package_problem(people):
    assert issues(BASE + "start:\n  who_is_here:\n" + people) == [
        "start.who_is_here[2].name" if "швець" in people else "start.who_is_here[1].name"]


def test_a_repeated_latent_power_is_taken_once():
    g = start(BASE + "  latent: [дар, дар]\n")
    assert g.camp.engine.profiles["player"].name == "Ярина"


def test_an_absurd_day_number_is_a_package_problem():
    assert issues(BASE + "start:\n  day: 100000000000000000\n") == ["start.day"]


def test_a_generated_name_never_takes_a_name_the_package_gives_later():
    root, stack = tempfile.mkdtemp(prefix="harness-pkg-"), fake_stack()
    one = BASE + "start:\n  place: ринок\n  who_is_here:\n    - role: коваль\n"
    first = newgame.open_package(stack, newgame.parse(one), root=root, name="g1")
    taken = next(p.name for c, p in first.engine.profiles.items() if c != "player")
    two = one + f"    - name: {taken.split()[0]}\n      role: швець\n"
    camp = newgame.open_package(stack, newgame.parse(two),
                                root=tempfile.mkdtemp(prefix="harness-pkg-"), name="g1")
    names = [p.name for c, p in camp.engine.profiles.items() if c != "player"]
    assert names[1] == taken.split()[0] and names[0].split()[0] != names[1]


def test_a_canon_persons_name_is_a_readable_problem_at_the_start():
    """Known only when the canon moment is built: the player is told which field to change, in
    Ukrainian, not the engine's English error."""
    g = start(BASE)
    g.open_package = lambda pkg: newgame.open_package(
        fake_stack(), pkg, root=tempfile.mkdtemp(prefix="harness-pkg-"), canon_db=False)
    cid = "vidmak_A_tavern"
    text = BASE + f"start:\n  canon: {cid}\n  who_is_here:\n    - name: Фольтест\n      role: коваль\n"
    r = TestClient(create_app(g)).post("/api/package/start", json={"text": text})
    assert r.status_code == 400 and r.json()["errors"][0]["field"] == "start.who_is_here[1].name"
    assert "Фольтест" in r.json()["errors"][0]["problem"]
