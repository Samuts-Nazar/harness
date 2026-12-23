"""Dialogue statistics (deferred minors of the profile): «?!» and «?..» are questions, and a
dash paragraph with no spoken words between two lines is not narration."""
from __future__ import annotations

from harness.profile import profile_from_text, profile_of_lines


def test_a_question_with_more_marks_is_still_a_question():
    p = profile_of_lines(["— Ти куди?!", "— А він?..", "— Добре.", "— Що?…"])
    assert p.question_share == 0.75


def test_a_dash_paragraph_without_speech_is_not_a_narration_gap():
    text = "\n".join(["— Так.", "—", "— Ні."] * 30)
    p = profile_from_text(text, "made up")
    assert p.narration_between_share == 0.0, p
