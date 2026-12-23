"""Records never call the player character "the player": they carry the name, which the usual
name mask turns into what is seen for whoever has not learned it (decisions: "A name is
knowledge", one canonical form applied when records are written). Fake providers only."""
from __future__ import annotations

import pytest

import test_names as tn
import test_world as tw
from conftest import diff, fact, narr
from harness.models import PLAYER, CharacterProfile
from harness.names import name_player
from harness.outcome import Outcome, record_death
from harness.world import news as nw
from harness.world.world import A_SEEK

SEEN = "чорнявий чужинець із золотими очима"


@pytest.mark.parametrize("before, after", [
    ("The player asked about the mill.", "Рагнар asked about the mill."),
    ("Horst gave the player character's horse water.", "Horst gave Рагнар's horse water."),
    ("Player asks Horst for ale. Horst nods to player.", "Рагнар asks Horst for ale. Horst nods to Рагнар."),
    ("A lute player sang; the players left.", "A lute player sang; the players left."),
    ("The dice game had one player too few.", "The dice game had one player too few."),
])
def test_only_the_player_character_is_renamed(before, after):
    assert name_player(before, "Рагнар") == after


def test_extracted_records_name_him_and_a_stranger_reads_what_is_seen():
    script = {
        "narrator": [narr("Дим.", speakers=["horst"]), narr("Дим.", speakers=["horst"])],
        "npc": ["Пиво є.", "Ще є."],
        "extractor": [diff(fact("The player asked Horst about the mill.", "player", 0.6), changes=(
            {"character": "horst", "category": "inventory", "op": "add",
             "item": "a coin from the player", "observable": True, "source": "player"},)), diff()],
    }
    eng, prov = tn.make(script)
    eng.turn("Що з млином?", speakers=["horst"])
    stored = [f.content for f in eng.facts.all_campaign(eng.scene.time)]
    assert "Рагнар asked Horst about the mill." in stored, stored
    assert not any("player" in c.lower() for c in stored), stored
    items = [i for (_c, i) in eng.live.snapshot()["horst"]]
    assert items == ["a coin from Рагнар"]
    eng.turn("А далі?", speakers=["horst"])
    seen = tn.npc_prompts(prov)[-1]
    assert f"{tn.ME} asked" in seen, "the memory is in his context, by what he can see"
    assert "Рагнар" not in seen and "the player asked" not in seen.lower()


def hidden_world(monkeypatch, rules=None, **kw):
    me = CharacterProfile(PLAYER, "Демон", "A demon.", appearance=SEEN)
    monkeypatch.setattr(tw, "PROFILES", [me, *tw.PROFILES[1:]])
    return tw.build(rules, **kw)


def test_an_agent_who_goes_looking_for_him_names_what_it_has_seen(monkeypatch):
    eng, w, _ = hidden_world(monkeypatch, {"offscreen_act": A_SEEK})
    eng.agents.promote("innkeeper", eng.scene)
    tw.miracle(eng, w, text="Demon turned the beer into blood")
    eng.leave_scene("innkeeper", stay_nearby=False)
    w.tick(eng.scene.time + 3 * 60)
    texts = [f.content for f in eng.facts.all_campaign(eng.scene.time)]
    told = [t for t in texts if "looking for" in t]
    intents = [i.payload["text"] for i in eng.intents.pending("innkeeper")]
    assert told and intents
    for text in told + intents:
        head = text.split(" (about:")[0]  # the news itself is masked at retrieval
        assert "the player" not in head and "Демон" not in head and SEEN in head, head


def test_a_rumour_of_a_stranger_does_not_carry_his_name(monkeypatch):
    eng, w, _ = hidden_world(monkeypatch)
    tw.miracle(eng, w, text="Демон turned every mug of beer into blood")
    made = w.resolve(eng.scene.time + 6 * 60)
    assert made
    for v in made:
        assert "Демон" not in v.payload["text"], v.payload["text"]
        assert v.payload["text"].startswith("The stranger turned")


def test_the_death_record_names_him():
    eng, _ = tn.make({})
    cause = eng.log.append("action", game_time=0, location="x", payload={})
    ev = record_death(eng, Outcome("fails", "circumstance", True, PLAYER, "he drank it"), cause)
    assert ev.payload["text"] == "Рагнар dies: he drank it"
