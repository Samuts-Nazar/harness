"""Third hardening round, line-by-line review of style, npcgen and the canon modules."""
import json

import pytest

import test_canon_ingest as ci
import test_canon_play as cp
from harness.canon.ingest import Ingestor
from harness.canon.play import CanonPlay
from harness.judge import FakeJudge, JudgeError
from harness.npcgen import infer_sex
from harness.providers import FakeProvider
from harness.style import beat_as_action, foreign_voice


# -- style ---------------------------------------------------------------------------------------
@pytest.mark.parametrize("own, other", [("Ярина", "Яр"), ("Ульфгільд", "Ульф"), ("Ейтнє", "Ейтне"),
                                        ("Рагнвальд", "Рагнар"), ("Аурелія", "Аурелій")])
def test_a_beat_of_the_speaker_is_not_taken_for_someone_with_a_similar_name(own, other):
    line = f"— Не знаю, — {own} відвела очі. — Питай інших."
    assert foreign_voice(line, own, [own, other]) is None
    theirs = f"— Не знаю, — {other} опустив голову. — Питай інших."
    assert foreign_voice(theirs, own, [own, other])


def test_a_word_that_begins_like_a_short_name_is_not_that_person():
    assert foreign_voice("— Ні, — ярко спалахнув і замовк. — Іди.", "Горст", ["Яр"]) is None
    assert foreign_voice("— Ні, — Яра штовхнув ліктем. — Іди.", "Горст", ["Яр"])


def test_a_short_name_inside_another_word_does_not_name_the_actor():
    assert beat_as_action("глянув на ярмарок", "Яр") == "Яр глянув на ярмарок."
    assert beat_as_action("рука Яра здригнулася", "Яр") == "Рука Яра здригнулася."


# -- npcgen --------------------------------------------------------------------------------------
def test_a_mans_trade_that_ends_in_ka_is_a_man():
    assert infer_sex("рибалка", role=True) == "m"
    assert infer_sex("корчмарка", role=True) == "f"


# -- canon in play -------------------------------------------------------------------------------
canon = cp.canon


def test_a_judge_that_did_not_answer_is_not_a_no_for_the_whole_campaign(canon):
    eng, play = cp.engine(), CanonPlay.at(canon, 3, 19, "place:owl")

    class Down(FakeJudge):
        def ask(self, state, questions):
            raise JudgeError("down")

    topic = "The price of ale at the inn"
    assert play.know_from_life(eng, "char:bart", topic, Down()) is None
    assert play.know_from_life(eng, "char:bart", topic,
                               FakeJudge({"background_knowledge": True})) is not None


def test_a_replay_of_a_run_with_a_failed_window_asks_no_model(tmp_path):
    """A window whose reply never parsed has no saved file (a longer one has only its two halves):
    replaying the run (documented as "no API calls") asked the model for that window again."""
    src = tmp_path / "book.txt"
    src.write_text(ci.TEXT, encoding="utf-8")

    def run(replies, **kw):
        prov = FakeProvider({"m": replies})
        rep = Ingestor(prov, "m", src, tmp_path / "c.db", raw_dir=tmp_path / "raw", first=4, last=12,
                       chapters=ci.CHAPTERS, log=lambda *_: None, **kw).run()
        return rep, prov

    j = json.dumps
    first, _ = run([j(ci.ENT), *["cut off"] * 2, j(ci.W1)])
    assert first["window_failures"] == 1 and first["counts"]["canon_event"] == 2
    again, prov = run([], replay=True)
    assert prov.calls == [] and again["counts"] == first["counts"]


def test_a_canon_name_read_while_other_threads_search_is_the_right_name(tmp_path):
    """One connection serves the turn and its worker threads; a read outside the lock could get
    another thread's row, nothing at all, or an error."""
    import sqlite3
    import threading

    from canon_fixture import make_store
    from harness.canon.retrieve import Canon
    con, _ = make_store()
    con.commit()
    copy = sqlite3.connect(tmp_path / "canon.db")
    con.backup(copy)
    copy.close()
    c, wrong = Canon(tmp_path / "canon.db"), []

    def work(read, right, n):
        for _ in range(n):
            try:
                got = read()
                if right is not None and got != right:
                    wrong.append(got)
            except Exception as e:  # noqa: BLE001
                wrong.append(e)

    names = [threading.Thread(target=work, args=(lambda e=e: c.name(e), c.name(e), 6000))
             for e in ("char:bart", "char:mirko", "place:owl")]
    searches = [threading.Thread(target=work, args=(lambda: c.search_unfiltered("мірошника знайшли"),
                                                    None, 500)) for _ in range(3)]
    for t in names + searches:
        t.start()
    for t in names + searches:
        t.join()
    assert wrong == []
