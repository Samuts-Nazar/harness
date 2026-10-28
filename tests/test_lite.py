"""Lite harness: card, retrieval, one turn with scripted models, the web endpoints."""
import json

from starlette.testclient import TestClient

from lite.core import Lite, character_card
from lite.server import create_app

PKG = """
version: 1
world: witcher
player:
  name: Тест
  description: Інженер з нашого світу.
  appearance: Русяве волосся.
  latent:
    - незвичне Джерело
  inventory:
    - {name: рюкзак, where: worn, container: true}
    - {name: ноутбук, where: рюкзак, notes: потужний}
"""


class Fake:
    def __init__(self):
        self.calls = []

    def complete(self, model, messages):
        self.calls.append((model, messages))
        user = messages[-1]["content"]
        return json.dumps({"outcome": "works", "p": 0.9, "reason": "easy", "speaking": ["Йеннефер"],
                           "present": ["Йеннефер"], "world": "", "time": "ранок першого дня",
                           "records": [{"text": "Йеннефер вдарила п'ятами коня.",
                                        "present": ["Йеннефер"], "place": "дорога"}]})

    def stream(self, model, messages):
        self.calls.append((model, messages))
        yield "Жінка ви"
        yield "тягла повід."


def make(tmp_path, tmp_card):
    p = Fake()
    models = {"decider": "d", "narrator": "n"}
    return Lite(tmp_path / "s", character_card(tmp_card), p, models), p


def test_card_has_inventory_and_hidden_latent(tmp_path):
    f = tmp_path / "c.yaml"; f.write_text(PKG, encoding="utf-8")
    card = character_card(f)
    assert "ноутбук (потужний)" in card and "рюкзак" in card
    assert "Unknown to the character himself" in card and "незвичне Джерело" in card


def test_turn_streams_records_and_retrieves(tmp_path):
    f = tmp_path / "c.yaml"; f.write_text(PKG, encoding="utf-8")
    lite, prov = make(tmp_path, f)
    out = "".join(lite.turn("Падаю на дорогу перед конем жінки."))
    assert out == "Жінка витягла повід."
    assert [m for m, _ in prov.calls] == ["d", "n"]               # decide, narrate: two calls a turn
    assert lite.store.find("конем", []) == []                    # nothing is recorded before turn 2
    assert lite.store.get_meta("present") == ["Йеннефер"]
    assert lite.history()[0]["text"] == out
    # the second turn records the first passage, sees it in its prompt, and finds the record later
    "".join(lite.turn("Дивлюсь на неї."))
    assert lite.store.find("що зробила Йеннефер з конем", ["Йеннефер"])
    narrate_user = [m for model, m in prov.calls if model == "n"][-1][-1]["content"]
    assert "Йеннефер вдарила п'ятами коня" in narrate_user and "Падаю на дорогу" in narrate_user


def test_web_endpoints(tmp_path):
    f = tmp_path / "c.yaml"; f.write_text(PKG, encoding="utf-8")
    lite, _ = make(tmp_path, f)
    c = TestClient(create_app(lite))
    assert c.get("/").status_code == 200
    r = c.post("/api/turn", json={"text": "Привіт"})
    assert r.status_code == 200 and "повід" in r.text
    assert c.get("/api/history").json()[0]["action"] == "Привіт"
    assert c.post("/api/turn", json={"text": " "}).status_code == 400


def test_failed_decider_does_not_stop_the_story(tmp_path):
    f = tmp_path / "c.yaml"; f.write_text(PKG, encoding="utf-8")
    lite, prov = make(tmp_path, f)
    orig = prov.complete
    prov.complete = lambda m, msgs: (_ for _ in ()).throw(RuntimeError("down")) if m == "d" else orig(m, msgs)
    assert "".join(lite.turn("Іду далі."))
