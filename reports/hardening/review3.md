# Independent review 3: the later fixes, alone and in combination

Range 68ef193..bffbef0, plus what landed until 12fda91. Offline only: fake provider and judge, no live model, no
real browser. Tests are in `tests/test_hardening_review3.py` unless said otherwise; each was seen failing first.

## How
- Every source diff of the range was read against the code around it and `docs/decisions.md`.
- Two throwaway random testers (not in the repo) broke the k-th model or judge call of a turn, once or from there on,
  mixed with cuts, retroactive cuts, model errors, challenges and reopens, on all four starts. After a failure the
  live log, state, scene, clock, map and people had to be as before; the kept narration had to be what was delivered;
  a reopened page had to equal the live one. In the app they also closed the game at a random moment.
- More than 10,000 turns, over 2,000 of them failed. In the last run (over 5,000 turns, after the fixes) nothing was
  left except a generated portrait, a cache that is kept on purpose.

## Verdict

| Fix | Verdict |
|---|---|
| Cut narration kept as delivered (552606f, 525610b) | ok, also with a failed turn, a model error, a reopen, a stop |
| ✋ cuts only the current passage (09fa229) | fixed: a gap (bug 5) |
| Failed turn in a world (c8d452d), page after it (c15f9b4) | fixed: gaps (bug 1); deferred canon events ok |
| Narration event id after a rejected draft (74a0a09) | ok |
| Names need a capital letter (8946bb0) | fixed: a leak (bug 2) |
| Container handover, one id is one item (d0c588c, 1bfcfa5, 07bfb9e) | fixed: a gap (bug 3) |
| Stop waits for the slow lane, stops with an open page (9e83b17, 62eda20) | ok; no hang or lost record. Also ok: kill in mid-turn, then reopen |
| Views that fail (7155861) | ok |
| One failed judge call and life knowledge (b8770d3) | ok; asked again only while the judge is failing |
| NPC line speaker (129b5cb) | ok, by reading |
| Shared canon connection, log cache, one read for memory files, damaged save check | ok |

No deadlock or bad lock order found. No new mechanic. No contradiction with `docs/decisions.md`.

## Bugs fixed

| # | Severity | Symptom and cause | Test (`test_…`) | Commit subject |
|---|---|---|---|---|
| 1 | medium | The budget cap raises an error the engine does not treat as a failed call. If it was reached in the middle of a turn, the undone turn could leave a newcomer's entry in the log (and their profile), an NPC made an agent, or a death of old age | `a_newcomer_does_not_stay_…`, `nobody_becomes_an_agent_…`, `a_death_of_old_age_…` | A turn the budget stopped leaves … |
| 2 | medium | Regression of 8946bb0: a name typed in lower case in an `*action*` reached onlookers who had not learned it. Now it is masked if the player character knew the name before; otherwise the word is left alone («марку» the coin) | `an_onlooker_does_not_read_…` | An onlooker does not read a name … |
| 3 | low | The player gives a full bag away and the NPC's line takes it; if that line was cut or rewritten, the contents were lost | `a_full_bag_taken_in_a_line_…` | A full bag taken in a line … |
| 4 | low | Older bug: a place added to the map by a canon event was gone after a reopen, so no trip there was possible | `a_place_a_canon_event_added_…` | A place that a canon event added … |
| 5 | low | ✋ pressed in the instant a passage ended hid the whole next passage | `a_press_just_as_a_passage_ends_…` (`app/tests/test_app_hardening_unseen.py`) | A press of the interrupt button … |

## Existing tests, 0caf9bf..HEAD
Five files that existed at 0caf9bf changed. None is weaker: `test_world.py` and `test_portrait_context.py` only gained
tests, `client_harness.js` gained a stub and a field, `test_app_final_review.py` swapped time limits for the order
of events, and `fake_vizima_living.jsonl` was re-recorded (compared: all 70 entries give the same replies,
only prompt hashes and order differ).

## Calls and speed, 0caf9bf against now
Same script, uninterrupted, the app with the offline stack. The calls of all 24 turns are equal turn by turn, by role
and by question.

| | inn, before | inn, now | Vizima, before | Vizima, now |
|---|---|---|---|---|
| Model calls, 24 turns | 199 | 199 | 127 | 127 |
| Judge calls, 24 turns | 98 | 98 | 147 | 147 |
| Turn, first 20 (median ms) | 21 | 20 | 26 | 22 |
| Turn, 280 to 300 (median ms) | 184 | 162 | 151 | 120 |
| Reopen after 300 turns, with the page (ms) | 45 | 42 | 99 | 92 |

Engine time only, model time is zero here. Other agents were using the machine, so differences under about 20% mean
nothing; there is no slowdown.

## Concerns for the owner
1. If the judge is down while a line is being corrected, the relationship points earned by that line are lost. The
   code says this is intended; it was seen in the random tests.
2. Stopping the app while the world is still thinking keeps the player's line with no answer to it.
3. In heard speech, a lower-case common word that looks like a name («марка») still counts as having heard the name.
   By reading only; rare.
4. A cut costs extra calls (see `unseen.md`). If one of them fails, the whole turn is taken back after the player has
   read part of it. This is the usual rule for a failed turn.
