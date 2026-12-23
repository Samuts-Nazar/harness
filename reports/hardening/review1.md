# Independent review 1: turn loop, state, knowledge, world

Range 0caf9bf..68ef193, the 41 commits that touch these modules. The other reviewer has the rest.
Offline only (fake provider and judge); nothing was checked with a live model.

## Method
- **Does the test need the fix?** For each of the 41 commits the source was put back to its parent and
  the commit's tests were run: all pass with the fix and all fail without it. For f800e88 the failure
  is an import error (the function is new), which proves less than an assertion.
- **Were existing tests weakened?** Three existing test files changed in the range: one wall-clock limit became an
  order-of-events check (`test_app_final_review.py`), a stub got a `close()`, `test_world.py` got one
  more test. None weakened.
- **Soak** (`tests/soak.py`): 15 sessions, 14 clean, one violation (see "Open", item 1).

## Commits judged

| Verdict | Commits |
|---|---|
| Fixed: regression or gap | f059136 (1), f800e88 (2), fec0530 (3), c36f8de (4) |
| Concern | 5619f97 (Open, item 2) |
| OK | d15856f 83350bf e2d35e5 1bb27b0 e8956bc 117c619 c97c093 8ce9d76 acfe124 781716f 0ba53cf 07a5840 ed74f39 4da7ba1 b01658d e119482 4ed50a2 6895763 c1bc19c 32a2705 0e262e6 66dfbb3 91976a0 ef03a56 37a5513 4680d50 dbf31e7 821c551 b2f8d32 d3e123f 8c55de8 90c6439 2a3ce95 fc06768 268ae08 57c5c3d |

By reading, no deadlock from the new `settle()` calls: the lock is re-entrant, and the app waits for the
slow lane before any correction. Clock and death read-only: no problem found.

## Fixed
Tests are in `tests/test_hardening_review1.py`; each was seen failing first.

| # | Severity | Symptom and cause | Test (`test_…`) | Commit subject |
|---|---|---|---|---|
| 1 | high | Ordinary lower-case words were masked as names. Shipped case: the Vizima player is «Демон», so the style sheet's «на всіх демонів» reached NPC prompts as the player's look. Ignoring case is older; f059136 widened it («марку» became Марко). Now a match in prose needs a capital, unless the profile name has none; the player's own typing stays loose | `an_ordinary_word_is_not_taken_for_a_name`, `the_style_sheets_oath_…` | Do not mask an ordinary lower-case word … |
| 2 | low | Old campaigns: an item stored as "the player's knife" could not be removed, because f800e88 renamed it in the removal too | `an_item_an_old_record_calls_the_players_…` | Old campaigns: an item recorded as "the player's" … |
| 3 | medium | After a failed correction the restored news had versions and reactions pointing at the dead event; the city guard reacted twice | `a_failed_correction_does_not_make_the_same_news_twice` | A failed correction keeps the restored news linked … |
| 4 | low | A cut between "ready" and the first word still wrote an empty line | `a_cut_as_the_line_begins_…` | A cut that lands just as a line begins … |
| 5 | medium | Older bug: "model error" on a narration left its listed actions, with their facts and state | `a_rewritten_narration_takes_…`, `a_failed_narration_rewrite_puts_…` | A rewritten narration takes back the observable actions … |
| 6 | low (rare) | Older bug: a person dead of old age still acted off-screen and could be let back into the scene | `a_dead_person_does_nothing_off_screen`, `a_dead_person_is_not_let_back_…` | A person who died of old age stays dead … |

A seventh (the page gave a told narration the number of a rejected draft) was reproduced here, but another
agent landed the same fix first (74a0a09), so mine was dropped.

Decisions taken:
- Fix 1 changes prompts, so `fake_vizima_living.jsonl` was re-recorded with `record_fake`. The replies
  are identical; prompt hashes, a random page token and the list of model roles differ.
- Fix 5 lists the actions of the rewritten narration again: one more extractor call per narration
  "model error" in prose mode.

## Open, for the owner
1. **Two items with one id.** Reproduced, not fixed; also on 68ef193, before this review. One line removes a
   letter, another line of the same turn gives a letter to someone else, which takes the freed id; rolling back the first line leaves
   both. Soak: `--seed 502 --turns 60 --start canon`, on ca2fbf5 or 525610b. It is the
   id-reuse question of `state.md`: forbidding reuse would lose the text of a handed-over letter.
2. Handing over a full container as "remove" plus "add" now loses its contents (5619f97). This follows "removed means
   gone"; a real handover would need its own operation.
3. A capitalised ordinary word at the start of a sentence («Марка впала») is still masked if someone
   unlearned has that name. In the player's own typing a lower-case common word can still teach a name.

Not reproduced, by reading only: name normalisation could turn «Галка» at the start of a sentence into a
character «Галька»; a hit during the catch-up part of a long wait does not stop the wait early.
