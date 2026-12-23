# Hardening: app/

Only the offline fake provider was used. Every item below was first reproduced by a failing test,
then fixed and pushed to `hardening`.

## Fixed

| Symptom | Cause | Test (app/tests/test_app_hardening_*) | Commit subject | Severity |
|---|---|---|---|---|
| Malformed request bodies or cursors gave 500; `{"text": null}` played a turn "None" | no body validation | server: `a_bad_body_is_never_a_500`, `a_turn_needs_a_text_string`, `bad_stream_cursor` | Server: malformed requests are 4xx... | low |
| After a restart an open page showed nothing; a page that missed turns showed a gap | event numbers restarted at 0; dropped events not signalled | events: all three | Stream: an old cursor... gets a reset | high |
| An error outside the engine call left the turn "thinking" for good | the turn thread did not reset the phase | game: `does_not_lock_the_game` | Game: an exception outside the engine call... | medium |
| A hidden second page paused the world; a turn from the other page never streamed | one visibility flag | game: `wakes_a_world_paused_by_a_hidden_page` | Server: a turn sent from a page resumes... | medium |
| Refused or failed "new game" was silent or a 500; composer stayed hidden after a finale; a dropped stream threw a script error | missing handling in page and server | client: first four | App: refused/failed new game is shown... | medium |
| A person given only by name was labelled by that name to a stranger | the name was the fallback look | package: `not_named_to_a_stranger` | Game packages: no name as a stranger's label... | medium (leak) |
| Same name twice, a repeated latent power or an absurd day broke the start | not validated | package: the next three, `generated_name` | same commit | low |
| Narration cut off by the player came back in full after reopening | only the full text was stored | reopen: first two | Reopen: narration the player cut off stays cut | medium |
| Damaged inks, translations, salt or ratings files stopped the game | narrow exception handling | files: `damaged_side_file`, `ratings_report` | Campaign side files... | low |
| Correction answers held the speaker's internal id, a hidden name in `detail`, an unmasked gesture | the engine result was returned as is | leaks: first two | Leak: correction answers... (two commits) | medium (leak) |
| Restart with another `--campaign` continued the saved game with the other scene | pointer shared, kind not checked | reopen: `continues_as_what_it_is` | Restart with another --campaign... | medium |
| The places list could fail while a turn added a place | dict read while another thread wrote | game: `places_list_survives` | Places list... | low |
| A package person named like a canon person gave an English engine error | checked only deep in the build | package: `canon_persons_name` | Game packages: a canon person's name... | low |
| A failed write of `current.txt` silently started a new game next launch | non-atomic write | files: `current_pointer` | Current-campaign pointer written atomically... | low |
| A failed new game from the final screen showed no reason | the screen covers the error bar | client: `final_screen` | same commit | low |
| Final chronicle showed an unknown attacker's real name and English "dies:" | stored record text shown as is | leaks: `final_chronicle` | Final chronicle... | medium (leak) |

## Playwright check

`app/tests/ui_check.py` passed on the final code (0255fee), no console errors. It was run with the
preinstalled headless shell through a local launcher outside the repository (the pip Playwright
looks for a newer browser build). With the full Chromium build instead, the only failure was a
404 for `/favicon.ico` (the app serves none); all steps before that final assert ran.

## Decisions taken

- The world still pauses while the app is hidden (decision kept); only a turn sent over HTTP
  counts as "someone is here".
- Cut narration is remembered app-side (`shown_narration.json`); the event log is unchanged.
- "Continue the current campaign" continues it as what it is; `--campaign` chooses new games.
- A package person who clashes with a canon name is refused, not merged.

## Left open

- The engine extracts facts from the whole narration, including the part the player cut off and
  never saw. The decision says unsaid text was never said; fixing it is an engine design change.
- The final chronicle also shows cut narration in full (same cause).
- A damaged `campaign.db` still stops the app at start; nothing safe to do without a choice.

## Not reproduced / not treated as bugs

- Untrusted text in the page: all rendering goes through `textContent`; no injection found.
- A YAML date that does not exist raises outside the parser's error type; the server already
  answers with a readable Ukrainian message.
- Reopening inn, Vizima and package campaigns after mixed turns: besides the cut narration, no
  difference in transcript, panel, cast, clock or places.
