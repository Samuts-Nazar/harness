"""Who hears the news of a town: only what reached the place, and only those who did not see it."""
from harness.models import HEARD, PLAYER, WITNESSED
from test_world import build, miracle


def _heard(eng, who):
    return [f for f in eng.facts.visible_to(who, 10**9)
            if any(k.character == who and k.how == HEARD for k in f.knowers)]


def _later(eng, w, days=3):
    eng.scene.time += days * 1440
    w.resolve(w.now)


def test_a_witness_does_not_also_hear_the_rumour_of_what_he_saw():
    eng, w, _ = build({"person_heard": True}, present=(PLAYER, "innkeeper", "trader"))
    miracle(eng, w, knowers=((PLAYER, WITNESSED), ("innkeeper", WITNESSED)))
    _later(eng, w)
    w.refresh_place()
    assert _heard(eng, "trader"), "someone who did not see it hears of it"
    assert _heard(eng, "innkeeper") == []


def test_what_only_the_authorities_were_told_is_not_heard_in_the_tavern():
    eng, w, _ = build({"person_heard": True}, present=(PLAYER, "innkeeper", "trader"))
    miracle(eng, w, knowers=((PLAYER, WITNESSED), ("innkeeper", WITNESSED)))
    eng.scene.time += 3 * 1440
    w.resolve(w.now, kinds=("authority",))
    assert w.eng.log.active(["news_version"])
    w._individual_hears("trader", "tavern")
    assert _heard(eng, "trader") == []
