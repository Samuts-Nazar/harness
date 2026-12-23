# Coverage and mutation testing

Task: tests for uncovered branches, first of all epistemic isolation and rollback. Every new test was
run against a deliberate break of the line it guards, and fails under it. Fake provider and fake judge only.

No production code was changed by this agent. No bug was reproduced: the new tests pass on the current code.

## Coverage (line + branch)

Both runs are the full suite. The "after" run also contains source changes and tests of the other
agents working in parallel, so the difference is not all from this work.

| | before | after |
|---|---|---|
| total | 89.0% | 93.9% |
| missed lines / branches, total | 1411 / 746 | 783 / 523 |
| harness/pipeline.py, missed lines / branches | 124 / 78 | 68 / 61 |
| app/game.py | 27 / 25 | 23 / 22 |
| harness/context.py | 14 / 14 | 8 / 6 |
| harness/items.py | 8 / 6 | 3 / 2 |
| harness/outcome.py | 9 / 1 | 3 / 1 |
| harness/world/world.py | 28 / 35 | 15 / 22 |

"after" was measured at 0dfcab0.

## Tests and mutations

"Failed: yes" means the test failed with the mutation applied. Files are `tests/test_hardening_*.py`
and `app/tests/test_hardening_app_*.py`.

| test | mutated file (harness/) | mutation | failed |
|---|---|---|---|
| isolation: a_fact_the_challenged_line_itself_produced_does_not_explain_it | knowledge.py | facts not filtered by `before` | yes |
| isolation: the_challenged_line_is_not_its_own_channel | knowledge.py | recent_dialogue ignores `before` | yes |
| isolation: words_said_out_of_the_speakers_hearing_are_not_a_channel | knowledge.py | no witness filter | yes |
| isolation: a_name_learned_after_the_line_does_not_explain_it | knowledge.py | names not filtered by `before` | yes |
| isolation: the_narrator_is_not_told_a_name_from_the_campaign_wishes[prose] | context.py | narrator prompt not masked | yes |
| isolation: the_narrator_is_not_told_a_name_from_the_campaign_wishes[json] | context.py | narrator prompt not masked (JSON mode) | yes |
| isolation: an_npc_is_not_shown_what_others_carry_hidden | context.py | others' hidden items listed | yes |
| isolation: rolling_back_how_someone_learned_a_fact_takes_the_knowledge_away | facts.py | rolled-back knower rows kept | yes |
| isolation: a_rolled_back_rumour_leaves_the_narrators_view | facts.py | rolled-back knower rows loaded | yes |
| rollback: a_turn_that_fails_after_reading_does_not_move_the_clock | pipeline.py | `sc.time -= read_minutes  # the reading did not happen either` → `pass` | yes |
| rollback: work_queued_for_a_failed_turn_does_not_run_on_the_next | pipeline.py | queued after-settle work is not cleared | yes |
| rollback: a_name_the_player_wrote_in_a_failed_turn_is_not_learned | pipeline.py | `cause_id=ev.id, note="named in the player's own words")` → `note="named in the player's own words")` | yes |
| rollback: a_rewritten_passage_is_not_told_about_an_earlier_turns_reading | pipeline.py | `if first.id < e.id < old.id and e.payload.get("reader") == P` → `if e.payload.get("reader") == PLAYER]` | yes |
| rollback: a_rewritten_passage_is_not_told_how_an_earlier_attempt_ended | pipeline.py | `if first.id < e.id < old.id and e.payload.get("actor", PLAYE` → `if e.id < old.id]` | yes |
| rollback: a_replaced_line_keeps_the_scenes_leak_used[cut] | pipeline.py | `lambda e: self._carry_leaks(leaks, e),` → `lambda e: None,` | yes |
| rollback: a_replaced_line_keeps_the_scenes_leak_used[model_error] | pipeline.py | `lambda e: self._record_leak(prep.view if prep is not None el` → `lambda e: None,` | yes |
| rollback: a_rewritten_gesture_uses_up_the_leak_its_prompt_carried | pipeline.py | `self._record_leak(prep.view if prep is not None else None, n` → `self.refresh_memory()` | yes |
| rollback: a_passer_by_of_a_failed_turn_is_not_in_the_reopened_campaign | pipeline.py | `if self._owns_conn:` → `self.refresh_memory()` | yes |
| rollback: a_failed_gesture_rewrite_keeps_the_gesture | pipeline.py | `self._restore(done, old.id)` → `self.refresh_memory()` | yes |
| rollback: a_line_put_back_after_a_failed_rewrite_can_still_be_taken_back_whole | pipeline.py | `cause_id=new.get(e.cause_id, e.cause_id))` → `cause_id=None)` | yes |
| rollback: a_rewritten_passage_is_recorded_like_the_first | pipeline.py | `self._extract_correction("narration", text, new, "regenerate` → `pass` | yes |
| rollback: a_rewritten_resolution_stays_a_resolution_of_the_same_outcome | pipeline.py | `if cause is not None and cause.type == OUTCOME:` → `if False:` | yes |
| canon_isolation: a_possible_secret_stays_secret_when_it_cannot_be_checked | canon/play.py | judge error is not caught | yes |
| canon_isolation: recall_returns_only_what_was_learned_by_then | canon/retrieve.py | `f"AND COALESCE(k.learned_t, r.t_from) <= ? ORDER BY k.entity` → `f"AND ? IS NOT NULL ORDER BY k.entity = ` | yes |
| canon_isolation: widely_known_news_is_no_secret | canon/retrieve.py | `WHERE loudness < 0.4")} - known` → `WHERE loudness < 9")}` | yes |
| canon_isolation: a_persons_own_way_of_knowing_wins_over_the_groups | canon/play.py | `if o["event"] not in best or o["holder"] == entity:` → `if True:` | yes |
| canon_isolation: an_unnamed_canon_person_is_acquainted_with_nobody | canon/play.py | `if pa.get("unnamed") or pb.get("unnamed"):` → `if False:` | yes |
| canon_isolation: people_who_meet_only_after_the_start_are_strangers | canon/play.py | `AND r.t_from <= ? LIMIT 1", (a, b, self.start.start_t)` → `AND ? IS NOT NULL LIMIT 1", (a, b, self.` | yes |
| canon_isolation: the_assistant_is_not_told_what_the_player_character_did_not_perceive | assistant.py | `engine.log.recent_dialogue(witnessed_by=PLAYER, limit=SEEN_L` → `engine.log.recent_dialogue(limit=SEEN_LI` | yes |
| app_isolation: the_panel_names_nobody_the_player_has_not_learned | app/game.py | `prose = [eng.ctx.mask(PLAYER, it.fact.content).rstrip(".") +` → `prose = [it.fact.content.rstrip(".") + "` | yes |
| app_isolation: the_people_drawer_holds_no_fact_only_others_know | app/game.py | `mem = eng.deriver.derive(PLAYER, eng.scene.time)` → `mem = eng.deriver.derive(PLAYER, eng.sce` | yes |
| app_isolation: a_name_brought_back_by_the_translation_is_masked_in_the_drawer | app/game.py | `done = iter(eng.ctx.mask(PLAYER, t) for t in tr(flat))` → `done = iter(t for t in tr(flat))` | yes |
| world_isolation: a_witness_does_not_also_hear_the_rumour_of_what_he_saw | world/world.py | `if f is None or any(k.character == person for k in f.knowers` → `if f is None:` | yes |
| world_isolation: what_only_the_authorities_were_told_is_not_heard_in_the_tavern | world/world.py | `covering = [col for col in self.collectives.values() if col.` → `covering = list(self.collectives.values(` | yes |
| perception: nothing_in_a_hidden_container_is_seen_even_when_it_is_open | items.py | `while True:` → `while True:` | yes |
| perception: losing_something_nobody_saw_is_not_noticed | pipeline.py | `elif ch.op == "remove" and was and items.is_observable(was, ` → `elif ch.op == "remove" and was is not No` | yes |
| perception: a_name_that_fits_two_items_changes_neither | items.py | `return None  # ambiguous` → `pass` | yes |
| perception: the_narrator_learns_the_notes_of_the_players_items_only | context.py | `f"{self.own_item(el, own_meta) if c == PLAYER else item} "` → `f"{self.own_item(el, own_meta)} "` | yes |
| perception: a_new_day_is_a_new_scene_toward_the_player | relations.py | `and last.game_time // DAY == scene.time // DAY` → `` | yes |
| perception: a_killing_outcome_makes_the_stakes_mortal | context.py | `if p.get("died"):` → `if False:` | yes |
| perception: an_npc_whose_act_worked_stands_over_the_player | context.py | `if p.get("actor") == character and p.get("verdict") in ("wor` → `if False:` | yes |
| perception: what_an_npc_said_before_someone_walked_in_is_not_listed_as_just_said | context.py | `if e.payload.get("speaker") == character and e.id > start]` → `if e.payload.get("speaker") == character` | yes |
| judge_down: quoted_speech_in_the_narration_is_still_refused | pipeline.py | `return has_quotes(text)  # no verdict` → `return False  # no verdict` | yes |
| judge_down: nothing_is_flagged_as_noticed_without_a_verdict | pipeline.py | `verdicts = {o: False for o in m["npcs"]}` → `verdicts = {o: True for o in m["npcs"]}` | yes |
| judge_down: a_loud_fact_is_recorded_without_an_attitude | pipeline.py | `self._note("attitude_unavailable", fact=f.id, error=str(got)` → `raise got` | yes |
| judge_down: a_name_said_aloud_is_learned_when_nobody_can_say_whom_it_names | pipeline.py | `self._note("name_check_unavailable", error=str(e))` → `self._note("name_check_unavailable", err` | yes |
| judge_down: a_turn_goes_on_without_reading | pipeline.py | `self._note("read_intent_unavailable", error=str(e))` → `raise` | yes |
| judge_down: the_relationship_stays_as_it_was | pipeline.py | a failed judgment counts as every switch hit | yes |
| judge_down: the_turn_goes_on_when_the_players_attempt_cannot_be_judged | outcome.py | `eng._note("outcome_unavailable", error=str(e))` → `raise` | yes |
| judge_down: an_attack_that_cannot_be_judged_kills_nobody | outcome.py | `eng._note("outcome_unavailable", error=str(e))` → `raise` | yes |
| judge_down: the_narration_is_not_skipped_when_the_director_is_down | pipeline.py | `self._note("director_unavailable", error=str(e), fallback="n` → `raise` | yes |
| judge_down: a_turn_stands_when_the_actions_of_the_narration_cannot_be_listed | pipeline.py | `self._note("actions_unavailable", error=str(e))` → `raise` | yes |
| judge_down: a_turn_stands_when_the_resolution_of_an_attack_cannot_be_narrated | pipeline.py | `self._note("resolution_unavailable", error=str(e))` → `raise` | yes |
| judge_down: a_rewritten_line_is_kept_when_it_cannot_be_checked | pipeline.py | `self._note("challenge_check_unavailable", npc=npc, error=str` → `return None` | yes |
| app_challenge: a_failed_challenge_keeps_the_line_reachable | app/game.py | `except Exception:` → `except Exception:` | yes |
| perception: losing_something_from_a_closed_bag_is_not_noticed | pipeline.py | remove is noticed by the stored flag alone, not real visibility | yes |

The mutation run over existing guards also showed that most isolation and rollback filters were
already caught by older tests (visible_to, narrator and NPC filters, transitive rollback, cut,
regeneration, relation revert, canon as-of filters).

## Surviving mutants left without a test

Redundant with a second guard, so breaking one alone changes nothing visible:

- context.py: the masks on recent lines, campaign records, noticed, attitudes, seen, the source name
  in "known" and the header reference. `ContextBuilder.finish` masks the whole prompt again.
- assistant.py: the mask on "noticed" (the final mask covers it).
- facts.py `FactStore.get`: the active filter, and with it the matching filters in attitudes.py and
  notices (the rows are also removed by cause rollback).
- app/game.py people drawer: dropping a sentence where the mask missed a form of the name.
- canon acquaintance and said-lines guards where the speaker is a witness anyway.

Not reachable through play now:

- facts.py: a campaign fact dated after the current time.
- readable.py: the rollback and clock restore after a failure that follows the read event
  (nothing that raises a judge or provider error runs there).
- app/game.py: a read event by a reader other than the player (NPCs do not read).
- an attitude set twice for the same fact.

Real but minor, not tested:

- context.py: the relation rung of an NPC toward another NPC when judging the scene's standing.

## What is left uncovered

- harness/canon/refine.py, canon/ingest.py, canon/check.py and the dev CLIs (demo, record_fake): offline
  book-processing tools, lowest priority.
- app/newgame.py: mostly input validation branches of the new-game form.
- harness/pipeline.py: judge or provider failure notes in side paths, and retries.
