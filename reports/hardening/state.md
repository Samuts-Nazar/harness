# Hardening: state, knowledge and the world

Every bug was reproduced by a failing test first. Tests are in `tests/test_hardening_state.py`.
Fake providers and judges only.

## Fixed

"Commit" is the commit subject. "Test" is the test name without `test_`.

### Epistemic isolation

| Severity | Symptom and cause | Test | Commit |
|---|---|---|---|
| high | The narrator prompt listed NPCs' hidden items and unaware elements: every state element of everyone present was rendered | `narrator_does_not_see_what_others_hide` | Keep what others hide out of the narrator's character state |
| high | Names leaked in inflected forms (multi-word names, names ending in ь/й/о) and with another apostrophe: only the last word declined | `every_apostrophe_masks_the_name`, `a_declined_name_is_masked` | Mask unlearned names in every declined form and with any apostrophe |
| medium | The prompt's "use these forms" list could offer an unlearned name (substring match in the glossary) | `the_name_list_of_a_prompt_offers_no_unlearned_name` | Do not list a name the reader has not learned in the prompt's name list |
| medium | A natural death far away reached the narrator: a fact with no knowers counts as scenery | `the_narrator_does_not_hear_of_a_death_far_away` | Do not tell the narrator of a death the player character was not there for |
| low | The same for a canon event elsewhere with no named people | `a_far_canon_event_with_no_people_is_not_the_narrators_scenery` | Do not give the narrator a canon event that happened elsewhere to nobody named |
| medium | "How does he know that?" accepted state the speaker is unaware of as their channel | `what_a_character_is_unaware_of_is_no_channel_of_theirs` | Do not treat state a character is unaware of as their channel for a challenged line |

### Rollback and corrections

| Severity | Symptom and cause | Test | Commit |
|---|---|---|---|
| medium | A challenged older line lost what had been heard before it (window taken from the newest lines) | `an_old_line_still_has_what_was_heard_before_it` | Challenging an old line looks at what was heard before it, not at the latest lines |
| low | Knowledge taught by a rolled-back event could never be learned again (the dead row blocked the insert) | `knowledge_rolled_back_can_be_learned_again` | Let a character learn a fact again after the event that taught it was rolled back |
| low | A replaced NPC line lost what the speaker had just noticed: the "shown" mark did not roll back with the line | `a_replaced_line_still_answers_what_the_speaker_noticed` | A replaced NPC line still answers what the speaker had just noticed |

### Model output parsing

| Severity | Symptom and cause | Test | Commit |
|---|---|---|---|
| medium | The LLM judge read `true` and "так" as no, took any non-answer as no, kept probabilities like 95 or NaN | `llm_judge_*` | Read odd LLM judge answers correctly |
| low | A malformed hosted decision answer crashed the turn or passed an option that does not exist | `hosted_judge_raises_judge_error_on_a_malformed_answer` | Raise JudgeError on a malformed hosted decision answer |
| low | A move dropped from the extractor diff still left its container opened | `a_dropped_move_does_not_leave_the_container_open` | Do not open a container for a move the extractor diff then drops |
| very low | A 400-digit notability raised OverflowError | `a_huge_number_is_a_rejected_diff_not_a_crash` | Reject a diff with a huge notability number instead of crashing |

### Items and reading

| Severity | Symptom and cause | Test | Commit |
|---|---|---|---|
| low | "key" could resolve to "monkey figurine" (substring match) | `an_item_is_not_resolved_by_a_part_of_a_word` | Match an item by whole words, not by a part of a word |
| medium | Reading found nothing when the book and the search term used different apostrophes | `a_search_finds_words_with_any_apostrophe` | Find a word in a readable text whichever apostrophe it is written with |

## Left as they are (need a decision)

- A new item with the name of a removed one gets the same id, so it inherits its text, notes or
  granted sense. Blocking reuse would lose the content of an item handed from one person to
  another (remove, then add). Telling the two apart needs a transfer operation.
- "щойно / сьогодні / вчора" counts spans of 24 hours, not calendar days (23:00 seen at 08:00 is
  "сьогодні"). An existing test pins this; `docs/decisions.md` says nothing.
- A place added to the map without links is 240 minutes away; the constant's comment says 60, the
  comment at the return says "far". Changing it changes how far news travels.
- A surname or first name alone ("Роше" for "Вернон Роше") is not masked: masking single words
  would also mask titles ("сержант").
- A name of four letters or more ending in "о" may mask a look-alike common word ("Марко" /
  "марки"). Over-masking was preferred to a leak.
- Timed effects expire only in `World.tick` (and `advance_offscreen`), as the decisions describe;
  a campaign without a world keeps them.
- A period summary is caused by the first off-screen update it is built from; rolling back only a
  later one would keep it (debug rollback only).

## Not reproduced / not a bug

- Replaying a log where a change outlives its element: already tolerated by the time of checking
  (fixed with the container removal fix elsewhere).
- Nothing was found in `db.py`, `belief.py`, `perception.py`, `portrait.py`, `decisions.py`,
  `memory.py`, `attitudes.py` apart from the items above, `world/pilot.py`, `world/clock.py`.

## Seen outside this area

- `app/tests/test_app_hardening_events.py::test_a_cursor_from_before_a_restart_gets_a_reset`
  failed twice under parallel load and passed alone; a later commit on the branch addresses it.
