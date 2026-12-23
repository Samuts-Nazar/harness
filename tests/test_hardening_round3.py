"""Third hardening round: items that change hands, in one turn and across a correction."""
import json

from conftest import make_engine, narr
from harness import readable
from harness.models import INVENTORY, PLAYER
from harness.state import StateChange


def _add(eng, name, iid, loc="worn", who=PLAYER, **kw):
    eng.apply_state_change(StateChange(who, INVENTORY, "add", name, True, id=iid, location=loc, **kw))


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
