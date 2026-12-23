"""What others can see of a character, and what the scene's standing is judged from."""
from harness import items
from harness.models import PLAYER
from harness.outcome import OUTCOME
from harness.relations import DAY
from harness.state import StateChange
from conftest import diff, make_engine, narr
from test_switches import yen_engine


def _known(eng, who):
    return " ".join(f.content for f in eng.facts.visible_to(who, 10**9))


def _add(eng, who, name, **kw):
    eng.apply_state_change(StateChange(who, "inventory", "add", name, **kw))


def test_nothing_in_a_hidden_container_is_seen_even_when_it_is_open():
    eng, _ = make_engine({})
    _add(eng, PLAYER, "a secret pouch", observable=False, id="item:pouch", location="worn")
    eng.apply_state_change(StateChange(PLAYER, "inventory", "open", "a secret pouch"))
    _add(eng, PLAYER, "a silver ring", observable=True, id="item:ring", location="in:item:pouch")
    assert "silver ring" not in _known(eng, "bard")
    snap = eng.live.snapshot()
    assert not items.is_observable(snap[PLAYER][("inventory", "a silver ring")], snap)


def test_losing_something_nobody_saw_is_not_noticed():
    eng, _ = make_engine({})
    _add(eng, PLAYER, "a stolen seal", observable=False)
    eng.apply_state_change(StateChange(PLAYER, "inventory", "remove", "a stolen seal", False))
    assert "seal" not in _known(eng, "bard")


def test_a_name_that_fits_two_items_changes_neither():
    eng, _ = make_engine({})
    for i, name in enumerate(("red flask", "old flask", "knife", "Knife")):
        _add(eng, PLAYER, name, id=f"item:{i}", location="worn")
    snap = eng.live.snapshot()
    assert items.resolve("flask", PLAYER, snap) is None
    assert items.resolve("the knife", PLAYER, snap) is None
    assert items.resolve("red flask", PLAYER, snap) == "item:0"


def test_the_narrator_learns_the_notes_of_the_players_items_only():
    eng, prov = make_engine({"narrator": [narr("N.")], "extractor": [diff()]})
    _add(eng, PLAYER, "amulet", observable=True, id="item:mine", location="worn")
    _add(eng, "bard", "locket", observable=True, id="item:his", location="worn")
    eng.ctx.item_meta = lambda: {"item:mine": {"notes": "warm to the touch"},
                                 "item:his": {"notes": "holds a lock of hair"}}
    eng.turn("I wait", speakers=[])
    prompt = [m for model, m in prov.calls if model == "narrator"][0][-1]["content"]
    assert "warm to the touch" in prompt and "lock of hair" not in prompt


def test_a_new_day_is_a_new_scene_toward_the_player():
    e = yen_engine()
    e.scene.time = DAY - 10
    e.ctx.relations.set("yen", PLAYER, "client", 0.1, 0.4, "t", e.scene,
                        key=e.ctx.relations.scene_key("yen", e.scene))
    before = e.ctx.relations.scene_key("yen", e.scene)
    e.scene.time = DAY + 10
    assert e.ctx.relations.scene_key("yen", e.scene) != before


def _outcome(e, **payload):
    e.log.append(OUTCOME, game_time=0, location="Рінде", payload=payload)


def test_a_killing_outcome_makes_the_stakes_mortal():
    e = yen_engine()
    _outcome(e, actor="inn", verdict="works", died=True)
    assert e.ctx.situation("yen", e.scene).stakes == "mortal"


def test_an_npc_whose_act_worked_stands_over_the_player():
    e = yen_engine()
    assert e.ctx.situation("yen", e.scene).power == "even"
    _outcome(e, actor="yen", verdict="works")
    got = e.ctx.situation("yen", e.scene)
    assert (got.power, got.stakes) == ("self", "high")


def test_what_an_npc_said_before_someone_walked_in_is_not_listed_as_just_said():
    eng, prov = make_engine({"narrator": [narr("N.")] * 2, "npc": ["The beer is sour.", "Hm."],
                             "extractor": [diff()] * 3})
    eng.turn("hello", speakers=["innkeeper"])
    eng.enter_scene("spy")
    eng.turn("hello again", speakers=["innkeeper"])
    prompt = [m for model, m in prov.calls if model == "npc"][-1][-1]["content"]
    assert "What you have already said" not in prompt


def test_losing_something_from_a_closed_bag_is_not_noticed():
    eng, _ = make_engine({})
    _add(eng, PLAYER, "a satchel", observable=True, id="item:bag", location="worn")
    _add(eng, PLAYER, "a sealed letter", observable=True, id="item:letter", location="in:item:bag")
    eng.apply_state_change(StateChange(PLAYER, "inventory", "remove", "a sealed letter", True))
    assert "letter" not in _known(eng, "bard")
