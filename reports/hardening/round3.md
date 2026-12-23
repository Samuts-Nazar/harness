# Hardening, round 3: left-over items and a line-by-line review

Fake provider only. Every fix has a test that failed first, unless the row says otherwise. Tests are in
`tests/test_hardening_round3.py` (A), `app/tests/test_app_hardening_round3.py` (B) and
`tests/test_hardening_round3_review.py` (C). Test names are given without `test_`.

## Items left by the earlier rounds

| Severity | Symptom and cause | Test | Commit |
|---|---|---|---|
| medium | One item in two places: when a cut line rolled back the removal, the item came back to its old holder while the new one kept it | A `a_letter_taken_in_a_line_that_is_cut_is_not_in_two_places`, `a_bag_that_changed_hands_keeps_its_contents_when_the_removal_is_rolled_back` | One item id is one item: a rolled-back removal does not leave the item in two places |
| medium | A full bag handed over, or put down and picked up, came back empty: its removal took the contents with it | A `a_full_bag_handed_over_keeps_what_is_in_it` and the four after it | A container handed over or picked up again keeps what is in it |
| medium | The same, when the add was written before the removal | A `a_handover_written_as_add_then_remove_is_the_same_handover` | A handover written as add, then remove, is the same handover |
| medium | A page view that failed after the turn: no `settled`, no final screen; a correction that was made was reported as failed | B `a_view_that_fails_after_the_turn_was_told_still_settles_it`, `the_final_screen_comes_even_when_a_view_fails`, `a_correction_that_was_made_is_not_reported_as_failed_when_a_view_fails` | App: a view that fails after a turn or correction costs neither it nor the final screen |
| high | Stopping the server just after a reply lost that turn's facts: nothing waited for the slow lane | B `stopping_the_server_just_after_a_reply_keeps_that_turns_facts`, `stopping_the_server_during_a_reply_keeps_what_was_told` | Stopping the server writes the last turn's records before it exits |
| medium | A damaged `campaign.db` stopped the app with a traceback, and two kinds of damaged file were changed by being opened | B `a_damaged_saved_game_is_named_and_left_as_it_is` | A damaged saved game is reported in plain words and its file is left as it is |
| low | Found on the way: with `#`, `?` or `%` in the folder's name a package game was not recognised as one. The same change in the canon store has no test of its own | B `a_package_game_in_a_folder_with_an_odd_name_continues_as_itself` | A saved game or canon store opens from a folder whose name holds #, ? or % |

- Item 1: soak seed 502 no longer fails on the current code. It does fail on the older commit `ca2fbf5`, and
  passes there with this fix applied.
- Stopping was also checked on a real server process with SIGINT and SIGTERM, just after a reply and in the
  middle of one: the facts are kept, and the stop takes about 3 seconds.
- Item 5, a failed translator or suggestion call: **refuted**. Both already cost nothing. The test
  `an_unavailable_translator_or_assistant_costs_nothing` (B) keeps it so. Errors of the same class elsewhere in
  `app/game.py` were real and are fixed in the views commit.

## Line-by-line review

| Severity | Symptom and cause | Test | Commit |
|---|---|---|---|
| medium | `harness/style.py`: a speaker whose name begins like another's (Ярина and Яр, Рагнвальд and Рагнар) had their own lines rejected as written for the other person. Words such as «ярко» also counted as Яр, and «ярмарок» made a beat lose its actor | C `a_beat_of_the_speaker_...`, `a_word_that_begins_like_a_short_name_...`, `a_short_name_inside_another_word_...` | NPC lines: a speaker whose name begins like another's is not writing for them |
| medium | `harness/canon/play.py`: when the judge failed once, "does not know this" was stored for the whole campaign | C `a_judge_that_did_not_answer_is_not_a_no_for_the_whole_campaign` | Life knowledge: a judge that did not answer is not a no for the whole campaign |
| medium, not seen in play | `harness/canon/retrieve.py`: threads share one connection, and names were read outside the lock. Under load a name came back as someone else's, as the bare id, or as an error | C `a_canon_name_read_while_other_threads_search_is_the_right_name` | Canon store: a read on one thread never gets another thread's rows |
| low | `app/newgame.py`: an invented player name could be that of a person in `who_is_here`; the start then failed with a misleading message | B `a_made_up_player_name_is_not_one_the_package_gives_somebody` | New game: an invented player name is not one the package gives somebody |
| low | `app/newgame.py`: `time: 20` meant 00:20 | B `an_hour_written_as_a_plain_number_is_an_hour`, `a_plain_number_that_is_no_hour_is_refused` | New game: `time: 20` is eight in the evening, not twenty past midnight |
| low | `app/newgame.py`: a garment named the same in the description and in the inventory stopped the start with an error | B `a_thing_both_in_the_look_and_in_the_inventory_does_not_stop_the_start` | New game: a garment both in the description and in the inventory does not stop the start |
| low | `harness/npcgen.py`: «рибалка» was given a woman's name | C `a_mans_trade_that_ends_in_ka_is_a_man` | A fisherman («рибалка») is not given a woman's name |
| low | `harness/canon/ingest.py`: `--replay` ("no API calls") called the model for a window that had failed in the saved run | C `a_replay_of_a_run_with_a_failed_window_asks_no_model` | Canon ingest: a replay never calls a model, also for a window that had failed |

## Not reproduced

- Odd value types in extraction JSON stopping `ingest.py`: 1356 variants tried. Only a whole number too large for
  the database (10^30 as a line number) stops it. Left: it is an offline tool and no real reply looks like that.
- `judge_event` with a reply that is not an object: 12 odd replies, none raised; most let the event stand.

## Decisions

- One id is one thing, and its latest standing `add` says where it is.
- The same name removed and added in one turn is a handover. So a bag burned and another of the same name bought in
  that same turn count as one bag. Across turns they are different bags.
- On stop, a reply being told is cut where it is. The app waits at most 60 seconds for the records.
- A damaged game is not repaired. The message names the file and says what the player can do.
- A bare `time:` of 0 to 23 is an hour; 24 to 59 is refused.
- A replay treats a window with no saved reply as failed and counts it in `window_failures`. It therefore cannot be
  used to finish an interrupted run.

## Left as it is

- Another character's item lying in someone's container is not taken away when that container is removed. Seen by
  reading, not tested; whose item it then is would be a design choice.
- A removal restored after a failed correction is replayed after a later add of the same thing. Seen by reading, not
  tested.
- The canon check writes "story day None" for events before day 1. Cosmetic.
- When the canon check cannot ask whether the campaign explains a difference, it rejects the text. This is the
  existing choice.
