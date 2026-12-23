"""A container that is gone takes what is inside it: nothing is left in a box nobody has."""
from conftest import make_engine

from harness import items
from harness.models import INVENTORY, PLAYER
from harness.state import StateChange


def _add(eng, name, iid, loc):
    eng.apply_state_change(StateChange(PLAYER, INVENTORY, "add", name, True, id=iid, location=loc))


def _bag_with_things():
    eng, _ = make_engine({}, item_ids=True)
    _add(eng, "bag", "item:bag", "worn")
    _add(eng, "pouch", "item:pouch", "in:item:bag")
    _add(eng, "coin", "item:coin", "in:item:pouch")
    _add(eng, "knife", "item:knife", "worn")
    return eng


def _names(eng):
    return sorted(e.item for e in eng.live.snapshot()[PLAYER].values())


def test_removing_a_container_removes_its_contents_too():
    eng = _bag_with_things()
    eng.apply_state_change(StateChange(PLAYER, INVENTORY, "remove", "bag"))
    assert _names(eng) == ["knife"]


def test_a_new_bag_with_the_same_id_is_empty_and_rollback_brings_everything_back():
    eng = _bag_with_things()
    ev = eng.apply_state_change(StateChange(PLAYER, INVENTORY, "remove", "bag"))
    _add(eng, "bag", items.mint_id("bag", items.all_ids(eng.live.snapshot())), "worn")
    assert _names(eng) == ["bag", "knife"]
    eng.rollback(ev.cause_id)
    assert _names(eng) == ["bag", "coin", "knife", "pouch"]


def test_an_expiring_container_with_an_expiring_thing_inside():
    eng, _ = make_engine({}, item_ids=True)
    eng.apply_state_change(StateChange(PLAYER, INVENTORY, "add", "bubble", True, id="item:bubble",
                                       location="worn", until=10))
    eng.apply_state_change(StateChange(PLAYER, INVENTORY, "add", "spark", True, id="item:spark",
                                       location="in:item:bubble", until=10))
    eng.expire_state(20)
    assert not eng.live.snapshot().get(PLAYER)
