"""A failed turn in a world campaign: the trip, the wait and everything the world did in it (canon
events, news, timed effects, who is where) did not happen. Fakes only."""
from __future__ import annotations

import pytest

from harness.judge import FakeJudge
from harness.models import APPEARANCE, PLAYER, Scene
from harness.pipeline import Engine, ExtractionRejected, ModelConfig
from harness.providers import FakeProvider, ProviderError
from harness.state import StateChange
from harness.world import clock as clk
from harness.world.canon_adapter import ListCanon, ScheduledEvent
from harness.world.places import vizima
from harness.world.world import World, pilot_collectives
from conftest import diff, narr
from test_world import PROFILES

T0 = 20 * 60
CANON = ListCanon([ScheduledEvent("fire", T0 + 6, "гробівець", (), "The crypt burns.", (), 0.9)])
CAST = {"innkeeper": "tavern", "drunk": "tavern", "trader": "market"}


def rules_for(what):
    """The world's reading of the player's turn."""
    rules = {clk.DURATION_TAG: {"wait": "hour", "nothing": "hour", "days": "days"}.get(what,
                                                                                      "minutes")}
    if what == "trip":
        rules[clk.MOVE_TAG] = "market"
    elif what != "nothing":
        rules[clk.WAIT_TAG] = clk.WAIT_FOR
    return rules


def campaign(root, rules, script):
    wmap = vizima()
    eng = Engine.create_campaign("c", FakeProvider(script=script), PROFILES,
                                 Scene(wmap.name("tavern"), (PLAYER, "innkeeper"), time=T0),
                                 root=root, models=ModelConfig(), narration="json",
                                 record_language=None, judge=FakeJudge(rules))
    w = World(eng, wmap, cast=CAST, canon=CANON, collectives=pilot_collectives(wmap))
    eng.apply_state_change(StateChange(PLAYER, APPEARANCE, "add", "a glowing mark", True,
                                       until=T0 + 5))
    return eng, w


def snapshot(eng, w):
    sc = eng.scene
    return {"time": sc.time, "location": sc.location, "present": sc.present,
            "outside": sc.outside, "log": [e.id for e in eng.log.active()],
            "state": {c: sorted(map(str, s)) for c, s in eng.live.snapshot().items()},
            "canon": w._executed(), "tick": w._last_tick(), "places": sorted(w.map.places),
            "knows": sorted(f.content for f in eng.facts.visible_to(PLAYER, 10**8))}


FAIL = {
    "narrator": {"narrator": [ProviderError("down")]},
    "npc": {"narrator": [narr("N.")], "npc": [ProviderError("down")]},
    "slow lane": {"narrator": [narr("N.")], "npc": ["Aye."], "extractor": ["broken"] * 4},
}


@pytest.mark.parametrize("defer", [False, True], ids=["settled", "deferred"])
@pytest.mark.parametrize("where", list(FAIL))
@pytest.mark.parametrize("what", ["trip", "wait", "days", "nothing"])
def test_a_failed_turn_gives_back_the_time_and_what_the_world_did(tmp_path, what, where, defer):
    speaker = "trader" if what == "trip" else "innkeeper"
    eng, w = campaign(tmp_path, rules_for(what), {**{k: list(v) for k, v in FAIL[where].items()}})
    before = snapshot(eng, w)
    kw = {"speakers": [speaker] if where != "narrator" else []}
    if where == "slow lane" and defer:
        w.play("Я йду.", defer_slow=True, **kw)
        eng.settle()
        assert isinstance(eng.slow_failure, ExtractionRejected)
    else:
        with pytest.raises((ProviderError, ExtractionRejected)):
            w.play("Я йду.", defer_slow=defer, **kw)
    assert snapshot(eng, w) == before
    eng.close()
    again = Engine.open_campaign("c", FakeProvider(script={"narrator": [narr("N.")],
                                                           "extractor": [diff()]}),
                                 root=tmp_path, models=ModelConfig(),
                                 judge=FakeJudge(rules_for(what)))
    w2 = World(again, vizima(), cast=CAST, canon=CANON)
    assert snapshot(again, w2) == before
    # and the same turn, sent again, happens once and whole
    w2.play("Я йду.", speakers=[])
    assert again.scene.time > before["time"]
    assert w2._executed() == {"fire"}
    assert not any("glowing" in str(x) for x in again.live.snapshot().get(PLAYER, {}))


@pytest.mark.parametrize("defer", [False, True], ids=["settled", "deferred"])
def test_a_failure_in_the_worlds_own_catch_up_takes_the_whole_turn_back(tmp_path, monkeypatch,
                                                                       defer):
    eng, w = campaign(tmp_path, rules_for("nothing"),
                      {"narrator": [narr("N.")], "extractor": [diff()]})
    before = snapshot(eng, w)
    monkeypatch.setattr(w, "_arrivals", lambda a, b: 1 / 0)  # after the canon events of the step
    if defer:
        w.play("Стою.", speakers=[], defer_slow=True)
        eng.settle()
        assert isinstance(eng.slow_failure, ZeroDivisionError)
    else:
        with pytest.raises(ZeroDivisionError):
            w.play("Стою.", speakers=[])
    assert snapshot(eng, w) == before


def test_a_trip_that_breaks_on_the_way_never_started(tmp_path, monkeypatch):
    eng, w = campaign(tmp_path, rules_for("trip"), {})
    before = snapshot(eng, w)
    monkeypatch.setattr(w, "refresh_place", lambda: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        w.play("Я йду.")
    assert snapshot(eng, w) == before


def test_a_failed_turn_does_not_undo_the_world_of_the_turn_before(tmp_path):
    eng, w = campaign(tmp_path, rules_for("trip"), {
        "narrator": [narr("N."), ProviderError("down")], "extractor": [diff()]})
    w.play("Я йду.", speakers=[], defer_slow=True)  # its slow lane is still to be done
    with pytest.raises(ProviderError):
        w.play("Далі.", speakers=[])
    assert w.here() == "market" and w._executed() == {"fire"} and eng.scene.time > T0
