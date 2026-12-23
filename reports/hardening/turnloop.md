# Hardening: the turn loop

Offline only: fake provider and fake judge, nothing checked with a live model. Every fix has a test
that was run and seen failing on the old code, and landed on `hardening` with a green suite.
Tests are in `tests/test_hardening_turnloop.py` (app: `app/tests/test_app_hardening_turnloop.py`).
"Severity" is about real play.

## Fixed

| Symptom and cause | Test (`test_…`) | Fix commit subject | Severity |
|---|---|---|---|
| "Model error" on a cut line left the "you interrupted X" record and the NPC's unsaid intent: neither was caused by the line | `model_error_on_a_cut_line_drops_its_interruption_and_unsaid_intent` | Rolling back a cut line also removes its interruption and unsaid intent | high |
| A correction made before the slow lane ran still got state changes from the removed line | `a_correction_before_settle_leaves_nothing_of_the_removed_line` | Settle the slow lane before a correction, cut or rollback | low (the app already waits) |
| A failed slow lane kept the reading minutes, did not put a walk-in back "nearby", kept a passer-by's profile | `failed_slow_lane_gives_back_…`, `…_puts_a_walk_in_back_…`, `…_drops_the_passer_by_…` | A failed slow lane undoes reading time and admissions like a failed turn | medium |
| Cut-in before a line's first word (or an empty model answer) wrote an empty line the player never sees; the line before it could no longer be corrected | `a_cut_before_the_first_word_…`, `an_empty_model_answer_…`, `a_cut_in_while_a_gesture_is_written_…` | A line of which nothing was said is not written as an utterance | high |
| A cut or regenerated line lost its speech part and the NPC's own actions; the beat text could teach names | `a_replacement_line_keeps_its_speech_and_beats` | A cut or regenerated line keeps its speech part and beats | medium |
| Extraction failing after a correction was written raised, so the app showed the old text while the log held the new one | `a_correction_stands_when_the_extractor_is_unreachable` | A made correction no longer fails when its extraction cannot run | medium |
| A failed regeneration put the text back but lost its facts, names, state changes, beats and interruption | `a_failed_regeneration_keeps_…`, `a_failed_narration_rewrite_keeps_…` | A failed correction puts back everything the removed output recorded | high |
| After such a failure the app held a dead event number, so the correction could not be asked again | `a_failed_model_error_can_be_asked_again` (app) | A failed model error or challenge can be asked again in the app | medium |
| "Model error" on narration kept the people that narration had brought in | `model_error_on_a_narration_removes_who_it_brought_in` | A model error on narration removes the people it brought into the scene | high |
| The engine could cut or regenerate a line after the story had moved on | `the_retroactive_window_closes_…`, `a_challenge_after_the_next_turn_…` | A line is rewound only while it is the last thing the world did | medium |
| `close()` dropped a pending slow lane | `close_applies_a_pending_slow_lane` | Closing the engine applies a pending slow lane | low |
| `*сідаю*.` made the full stop a spoken line of the player | `a_split_action_with_a_closing_full_stop_is_not_speech` | Punctuation left after an action is not a spoken line | low |
| Removed lines still steered the choice of reply length and the dialogue report (memory only) | `removed_lines_leave_the_session_lines` | Removed or rolled-back lines no longer count in the session's line statistics | low |
| After death a challenge rewrote a line, and model error and cut were accepted by the engine | `nothing_is_rewritten_after_the_character_dies` | After the character's death no line is cut, regenerated or corrected | medium |
| When every narration draft was rejected, the delivered one could still decide the player's actions | `last_resort_narration_still_does_not_act_for_the_player` | The last-resort narration does not act for the player character | medium |
| After the character died, further hostile acts were judged and narrated, giving a second death; an unnamed actor's act read ": A man…" | `after_the_character_dies_no_further_act_is_resolved`, `an_act_by_nobody_in_particular_…` | No further act is resolved against a dead character; no stray colon for unnamed actors | medium |

## Decisions taken
- The retroactive window and regeneration follow decisions.md: only while the line is the last world
  output. An older challenged line gets the stored correction but is not rewritten.
- A failed correction writes the removed records again as new events (the log stays append-only);
  the player's correction note is kept.
- After death "how does he know that?" still answers, but writes nothing.
- A line of which nothing was said leaves only the NPC's private intent; no "interrupted" record.

## Not reproduced
- Dropping sentences from a book-form line turning speech into an action: the parser coped.
- A removed line using up an observation: already fixed by another agent's commit.
- Odd director or judge answers (unknown option, unknown shape) crashing a step: handled in code.

## Left as is
- If every draft contradicts canon, the last one is still delivered. Refusing it needs a design choice.
- A regenerated line's records and relationship re-judge use the current time, not the turn's
  (narrow window; also noted in handoff.md).
- Seen in code, not reproduced or tested: in a world campaign, travel or waiting happens before the
  scene turn, so a failed turn probably does not give that time back.
