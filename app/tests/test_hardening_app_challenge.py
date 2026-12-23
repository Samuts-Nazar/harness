"""A challenge whose regeneration fails leaves the page able to ask again."""
from harness.providers import ProviderError

from test_app_corrections import _no_local_character_file, last, make  # noqa: F401


def test_a_failed_challenge_keeps_the_line_reachable():
    g, c, stack = make()
    stack.judge.rules["knowledge_channel"] = "none"
    line = last(g, "npc")
    real = stack.provider.complete

    def down(model, messages):
        raise ProviderError("down")

    stack.provider.complete = down
    body = {"event": line["event"], "explanation": "звідки?"}
    assert c.post("/api/challenge", json=body).status_code >= 400
    stack.provider.complete = real
    now = last(g, "npc")
    assert now["event"] == g.eng.last_world_output().id != line["event"]
    g.rate(now["event"], "npc", "up")  # what the page shows is a line the game knows
