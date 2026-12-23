"""Hardening: corrections over HTTP. Fake stack, no network."""
from harness.providers import ProviderError

from test_app_corrections import _no_local_character_file, last, make  # noqa: F401


def test_a_failed_model_error_can_be_asked_again():
    g, c, stack = make()
    line = last(g, "npc")
    real = stack.provider.complete

    def down(model, messages):
        raise ProviderError("down")

    stack.provider.complete = down
    body = {"event": line["event"], "explanation": "не так"}
    assert c.post("/api/model_error", json=body).status_code >= 400
    stack.provider.complete = real
    now = g.state()["transcript"]
    assert [t for t in now if t["kind"] == "npc"][-1]["event"] == g.eng.last_world_output().id
    # the page still holds the id it had before the failure
    r = c.post("/api/model_error", json=body)
    assert r.status_code == 200, r.text
    assert last(g, "npc")["event"] == g.eng.last_world_output().id != line["event"]
