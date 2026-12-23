"""Third hardening round: items that change hands, in one turn and across a correction."""
import json

from conftest import make_engine, narr
from harness import readable
from harness.models import INVENTORY, PLAYER
from harness.state import StateChange


def _add(eng, name, iid, loc="worn", who=PLAYER):
    eng.apply_state_change(StateChange(who, INVENTORY, "add", name, True, id=iid, location=loc))


def _op(who, op, item, source, **kw):
    return {"character": who, "category": "inventory", "op": op, "item": item,
            "observable": True, "source": source, **kw}


def _diff(*changes):
    return json.dumps({"new_facts": [], "state_changes": list(changes)})


def _meta(eng, **meta):
    with eng.conn:
        eng.conn.execute("INSERT OR REPLACE INTO campaign_meta (key, value) VALUES (?,?)",
                         ("inventory_meta", json.dumps(meta)))


def _held(eng, who):
    return {e.item: e.id for e in eng.live.snapshot().get(who, {}).values()}


def _engine(*diffs, npc=("Aye, I take it and go.",)):
    return make_engine({"narrator": [narr("The bard holds a letter.")], "npc": list(npc),
                        "extractor": list(diffs)}, item_ids=True)[0]


# -- one id, one item ----------------------------------------------------------------------------
def test_a_letter_taken_in_a_line_that_is_cut_is_not_in_two_places():
    """The innkeeper's line takes the letter, the narration gives it to the bard; the line is cut.
    The narration stands, so the bard has it, with its text, and nobody has a second one."""
    eng = _engine(_diff(_op(PLAYER, "remove", "letter", "innkeeper"),
                        _op("bard", "add", "letter", "narration", location="in_hand")), _diff())
    _add(eng, "letter", "item:letter")
    _meta(eng, **{"item:letter": {"content": "Come at dawn."}})
    eng.turn("Here.", speakers=["innkeeper"])
    eng.interrupt_retroactive(1)
    assert _held(eng, "bard") == {"letter": "item:letter"} and _held(eng, PLAYER) == {}
    assert readable.readable_held(eng, "bard") == {"item:letter": "letter"}


def test_a_bag_that_changed_hands_keeps_its_contents_when_the_removal_is_rolled_back():
    eng = _engine()
    _add(eng, "bag", "item:bag")
    _add(eng, "coin", "item:coin", "in:item:bag")
    gone = eng.apply_state_change(StateChange(PLAYER, INVENTORY, "remove", "bag"))
    _add(eng, "bag", "item:bag", who="bard")
    eng.rollback(gone.cause_id)
    assert _held(eng, PLAYER) == {}
    assert _held(eng, "bard") == {"bag": "item:bag", "coin": "item:coin"}


# -- a full container handed over ----------------------------------------------------------------
def _packed():
    eng = _engine()
    _add(eng, "bag", "item:bag")
    _add(eng, "pouch", "item:pouch-2", "in:item:bag")
    _add(eng, "coin", "item:coin", "in:item:pouch-2")
    return eng


def _commit(eng, *changes, sources=("innkeeper", "narration")):
    evs = {s: eng._utterance(s, "x") for s in sources}
    eng.provider.script["extractor"] = [_diff(*changes)]
    eng._commit(eng._extract([(s, "x") for s in sources]), evs)
    return evs


def test_a_full_bag_handed_over_keeps_what_is_in_it():
    eng = _packed()
    _commit(eng, _op(PLAYER, "remove", "bag", "innkeeper"),
            _op("bard", "add", "bag", "narration", location="in_hand"))
    assert _held(eng, PLAYER) == {}
    assert _held(eng, "bard") == {"bag": "item:bag", "pouch": "item:pouch-2", "coin": "item:coin"}
    assert [e.item for e in eng.live.observable("bard")] == ["bag"], "the closed bag hides them"


def test_an_open_bag_put_down_and_picked_up_stays_open_and_full():
    eng = _packed()
    eng.apply_state_change(StateChange(PLAYER, INVENTORY, "open", "bag"))
    _commit(eng, _op(PLAYER, "remove", "bag", "narration"),
            _op(PLAYER, "add", "The bag", "narration", location="on:floor"))
    assert _held(eng, PLAYER) == {"The bag": "item:bag", "pouch": "item:pouch-2",
                                  "coin": "item:coin"}
    assert [e.item for e in eng.live.observable(PLAYER)] == ["The bag", "pouch"]


def test_an_item_handed_over_keeps_an_id_that_is_not_the_plain_one():
    eng = _engine()
    _add(eng, "letter", "item:letter-2")
    _commit(eng, _op(PLAYER, "remove", "letter", "narration"),
            _op("bard", "add", "letter", "narration"))
    assert _held(eng, "bard") == {"letter": "item:letter-2"}


def test_a_bag_burned_in_one_turn_is_not_full_again_when_another_is_bought_later():
    eng = _packed()
    _commit(eng, _op(PLAYER, "remove", "bag", "narration"))
    _commit(eng, _op(PLAYER, "add", "bag", "narration"))
    assert _held(eng, PLAYER) == {"bag": "item:bag"}


def test_a_handover_rolled_back_puts_the_full_bag_back():
    eng = _packed()
    evs = _commit(eng, _op(PLAYER, "remove", "bag", "narration"),
                     _op("bard", "add", "bag", "narration"))
    eng.rollback(evs["narration"].id)
    assert _held(eng, "bard") == {}
    assert _held(eng, PLAYER) == {"bag": "item:bag", "pouch": "item:pouch-2", "coin": "item:coin"}


def test_a_handover_written_as_add_then_remove_is_the_same_handover():
    eng = _packed()
    _commit(eng, _op("bard", "add", "bag", "narration"),
            _op(PLAYER, "remove", "bag", "narration"))
    assert _held(eng, PLAYER) == {}
    assert _held(eng, "bard") == {"bag": "item:bag", "pouch": "item:pouch-2", "coin": "item:coin"}


def test_a_thing_got_and_used_up_in_one_turn_is_gone():
    eng = _engine()
    _commit(eng, _op(PLAYER, "add", "bread", "narration"),
            _op(PLAYER, "remove", "bread", "narration"))
    assert _held(eng, PLAYER) == {}
