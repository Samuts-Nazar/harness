# Hardening: canon, providers, generators, eval kit

Scope: `harness/canon/`, `npcgen`, `providers`, `models`, `settings`, `assistant`, the style and text checks,
`glossary`, `demo`, `evalkit`, `check_key.py` (read only). Every bug was first reproduced by a failing test.
Fake providers, mock transports and a local HTTP server only; the real canon stores are absent, so the canon
tests use invented data. New tests: `tests/test_hardening_{canon,providers,text,timeline,demo}.py`.

## Fixed

Severity: **high** = a character gets knowledge it has no channel to, or play is visibly wrong in normal use;
**medium** = reachable, wrong or crashing under less common conditions; **low** = tools or rare input.
Test names are in the `test_hardening_*` file of the matching area.

| Severity | Symptom and cause | Test | Commit subject |
|---|---|---|---|
| high | A rejected NPC line was retried with the text of canon records in the NPC's prompt: the guard searches all of canon, also future events and other people's secrets | `a_rejected_npc_line_is_retried_without_the_canon_text` | Canon guard: a rejected NPC line is retried without the canon records in its prompt |
| high | People the book tells about an event days later learned it the moment it happened | `someone_who_learns_an_event_days_later_is_not_told_when_it_happens` | Canon events: people the book tells later no longer learn them the moment they happen |
| high | Life knowledge of one topic was returned for another, and one "no" silenced later topics: any shared word ("the") made two topics equal | `life_knowledge_of_one_topic_is_not_returned_for_another`, `one_no_does_not_silence_every_topic_sharing_a_small_word` | Canon background: one shared word no longer makes two topics the same |
| medium | A person only talked about was placed at the place of the talk; the "usual place" of a person could come from the future | `a_person_only_talked_about_is_not_placed_at_the_talk`, `usual_place_in_the_life_context_is_not_taken_from_the_future` | Canon calendar: people only talked about are not placed there, ... |
| medium | "A girl from the inn" was identified as the innkeeper (shared first letters) | `a_mention_is_a_canon_person_only_by_a_form_of_the_whole_word` | Canon identify: a mention of the inn is not the innkeeper |
| medium | A verdict "differently" without a new summary told the story as "None" | `a_missing_new_summary_is_not_the_word_none` | Canon verdict without a new summary ... |
| medium | A 200 answer without a message raised `KeyError`, so the fallback model was never tried; a streamed chunk containing U+2028 lost its text | `a_200_answer_without_a_message_is_a_provider_error`, `stream_keeps_text_with_unicode_line_separators` | Providers: an answer without a message is a ProviderError; ... |
| medium | An API key with a trailing CR/LF made the error message quote the whole key | `a_key_with_a_stray_newline_is_sent_clean_and_never_quoted_in_an_error` | Keys: strip the API key, ... |
| medium | A decision answer of the wrong shape raised past the backup judge; a recorded judge failure replayed as a miss | `a_malformed_decision_answer_is_a_judge_error`, `a_recorded_judge_failure_replays_as_the_same_failure` | Judge answers of the wrong shape are a JudgeError, ... |
| medium | The offline demo (in the README) crashed in its second turn: its script no longer matched the default narration and dialogue modes | `offline_demo_plays_every_turn` | Fix the offline demo: ... |
| low | After reopening a campaign, canon people admitted earlier were forgotten when acquainting a new one | `people_admitted_before_a_reopen_are_still_acquainted_by_canon` | Canon cast: acquaintance with people admitted before a reopen ... |
| low (not used by play) | `recall` counted an untimed knower row as known before the event; a group's row could replace the holder's own | `a_knower_row_without_a_time_is_not_knowledge_before_the_event`, `a_persons_own_way_of_knowing_wins_over_their_groups` | Canon recall: ... |
| low | Re-ingestion: knowledge learned from a later statement was moved back to the original event's time | `refine_keeps_the_time_of_something_only_learned_by_a_later_statement` | Canon refine: knowledge shown by a later statement keeps that time, ... |
| low | Ingestion, refine and timeline: values of the wrong type or absurd days in model JSON crashed the run or were stored | `wrong_value_types_in_extraction_json_are_dropped_not_fatal`, `refine_drops_wrongly_typed_reply_values`, `an_arbiter_day_that_is_no_story_day_is_ignored` | Canon ingestion / refine / timeline: ... |
| low | An odd portrait reply (bad date, deep nesting, no text) raised | `an_unusable_portrait_reply_is_none_not_a_crash` | Generated portraits: an unreadable reply never raises |
| low | A suggestion ending in a quoted phrase lost its closing quote | `quotes_are_taken_off_a_suggestion_only_when_they_wrap_it` | Turn suggestions keep quotes balanced |
| low | One failed turn in an eval session was reported on every later row | `a_turn_error_is_reported_on_its_own_session_row_only` | Eval sessions: a turn's error ... |

## Decisions taken

- A canon event is granted at once only to those who know it by then. Later learners may still hear it as news
  in the world; dating their knowledge forward was left out because news spread counts every knower as present.
- The retry note for a canon contradiction no longer says what was contradicted (the dev log still does).
- Identification uses a stricter word-form match; ranking in retrieval keeps the loose one.
- Two topics are the same when every meaningful word of the shorter one is in the longer one. A rephrasing with
  other words is now judged again.

## Seen and left

- The canon guard also compares lines with events that have not happened yet, so it can reject a line that
  contradicts only the future. Whether it should is a design choice.
- `canon_event.review = 'dropped'` is not filtered anywhere; nothing in the code sets it.
- Glossary Latin forms match in any case, so a plain English phrase such as "under the fox" in a record would
  become a tavern name. A data choice; no real occurrence found.
- A stream the player interrupts is not counted in the spend total: the cost arrives only in the last chunk.
- `ingest --lines` past the end of the file fails with a bare `IndexError` (developer command, message only).
- `check_key.py` was read, not run.

## Not reproduced

- FTS queries built from user text with quotes, operators or empty strings: no error (only letter words reach
  the query).
- Crashes in the style, repetition, metaphor, glossary and suggestion parsing on random odd text: a 40 s random
  run found none.
