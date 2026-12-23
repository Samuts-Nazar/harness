# Hardening: the open items of docs/HANDOFF.md

Offline work only: fake provider, no network model calls. Nothing here was checked with a live model.
Every fix has a test that failed on the old code (run, seen failing) and landed on `hardening`
with a green full suite.

## 1. Flaky `test_stream_and_state_answer_while_slow_translations_run`
The race was in the test, not in the game. The fake slow lane lasts milliseconds, so a busy
machine could miss the "idle but still running" window («never reached its slow lane»), or swap the
translator after the views were already made. The test now holds the slow lane until the
translator is swapped, and checks "no request waited for the translator" by order of events
instead of wall-clock limits. No app code changed, no longer timeouts, no reruns.
Proof: 90 runs, 70 of them under CPU load (8 busy processes on 4 cores), 40 with `-n 4`; 0
failures. A mutation (views computed under the game lock) makes it fail.
Commit: "Fix the flaky slow-translations test".

## 2. `test_vizima_on_the_real_canon_store` with `HARNESS_CANON_DB` set
Already fixed before this work by commit 8676a7a (2026-10-28): the old body asked `canon_path()`
again after the fixture had removed the variable. With the old test body and a synthetic store the
failure reproduces; the current one passes. Nothing changed; the HANDOFF note is stale.
Full suite with a synthetic store of the arc's shape at `HARNESS_CANON_DB` (also with a missing
`HARNESS_CANON_DB_BE`) and with a non-existent path: all pass. With a store that lacks Geralt, two
"real store" cases of `test_start_points.py` fail: that is the test checking the data it was given.
**Not checked:** the real `pilot_v3.db` and `be.db` (absent here).

## 3. "the player" in records
Fixed in code, no prompt changed. Extractor facts and items, the off-screen "went looking for"
note and its intent, a changed canon event and the death record now name the character. Records
keep one canonical name; the existing mask shows the appearance to whoever has not learned it. A
note only one person holds is written by what that person knows. A rumour among people who never
heard the name says "the stranger" (before, a record that already held the name went to the
rumour writer as is).
Decisions: old campaigns keep their old wording (no rewrite of the log); reader records (the
content of a document) and prompt instructions that say "the player" are left alone; a lute or
dice player is not renamed.
Commit: "Records name the player character, never \"the player\"".

## 4. One spelling per name
A near-spelling («Зоска» for «Зоська») passed the name mask, so narration could show an unlearned
name. Narration, lines and records now write every character's name as the profile does (soft sign,
apostrophe, г/ґ), and the mask knows the dative of names in -ка/-га/-ха («Зосьці», «Ользі»).
Left alone: lower-case and longer words, another character's own name, forms like «Лорєля», and
«Грім» opening a sentence. A sweep of the repository's Ukrainian text with all invented and
glossary names found only real variants. Other kinds of misspelling (a lost or doubled letter)
are not covered.
Commit: "One spelling per character name, in code".

## 5. Deferred minors
Status: **fixed** here; **done** = already fixed earlier; **harmless** = style, performance, test
quality or cosmetic, not worth changing; **owner** = needs a decision; **new** = new mechanics.

### reports/dialogue
| Item | Status |
|---|---|
| T1 wordless dash paragraph counted as narration | fixed (affects only rebuilding `profile.json`, not rebuilt: corpus absent) |
| T1 `is_question` misses «?!», «?..» | fixed |
| T1 obscure `runs.append` idiom | harmless |
| T1 distance() shows zero narration metrics | done (speech-only comparison) |
| T1 load_profile/CLI untested, silent defaults | harmless |
| T2 two decision-count sources may drift | harmless (debug view) |
| T3 prompt and fit bounds differ; language line twice | done |
| T3 `_FROM_BINS`, LONG cap, weak shape test, comment | harmless |
| T3 "The character" replace hack; dashless gesture output | done |
| T4 fake_next_floor does not filter; stacks Question rebuild | harmless (offline fake) |
| T5 code-choice count, brittle fake, imports | harmless |
| T5 empty narration bubble | done |
| T6 vacuous assert, `__import__`, long lines, session_lines reset on reopen | harmless |
| T7 empty-turn / cut-in / unsaid-intent test gaps | harmless (test gap) |
| T7 slow-lane retract lands in the new turn | done |
| T7 fixed sleep, double send, `#dockBusy` | done or harmless |
| T7 a tap while selecting text skips the pace | harmless |
| T8 experiment scripts and report wording | harmless |
| T8 exchange test flaky | done |
| T9 last-resort narration does not mask names in `actions` | harmless (JSON narrator only; the app uses prose) |
| T9 removal of absent people may remove nothing; pronoun sentences stay | owner (needs a typed check) |
| T10 judge error lets a candidate through | harmless (logged, by design) |
| ui_check timing flake | not checked (no browser run) |

### reports/ui
| Item | Status |
|---|---|
| live_t14 KeyError | done |
| new token salt resets old inks; salt file not atomic | harmless (colours only) |
| ink flush race / flush under lock; context render under lock | done |
| vacuous known-facts test | harmless |
| known facts translated each turn | done (cached) |
| facts matched to people by substring | fixed |
| no rule against feelings; assistant calls in turn counts | done |
| "more" suggestions race; test-only helper; manual patching | harmless |
| name tag flash, short labels, `_prevTok`, replay heuristic | done (client rewritten / turn ids) |
| classic-mode refusal test; long lines | harmless |
| gestures not markable | done |
| tone uncapped | done |
| package body read before the size check | harmless (local single user) |
| over-masking, uninflected drawer names, `_claim` polling | harmless |

### reports/portraits
| Item | Status |
|---|---|
| non-dict switch entry crashes; `when` values unchecked | fixed |
| blank required strings pass; truncation order; no loader tests | harmless |
| negation looks one word back; «друга» read as friend | fixed |
| age may reach prompts; double log scan; rare branches | harmless |
| "drawn" matches a face, not only a weapon | fixed |
| bundled package title/pitch uncapped | harmless (our files) |
| non-seedable rung with stranger numbers; import order | harmless |
| regen re-judge uses current time | harmless (narrow window) |
| slow lane extracts from a regenerated line | done |
| `relation_changed` on unchanged turns; standing line outside budget | harmless |
| no per-settle cap on short portraits; one bad stance drops all | done |
| ladder coverage, repeated blocks, double save, long header | harmless |
| person with free text named like a glossary name | harmless (author's text) |
| corrupt cached portrait never remade | harmless (needs a damaged database) |
| portrait state survives a failed slow lane | harmless (cache by design) |
| prompt asks 4-5 stances where spec says 3-4 | owner |
| nobody answers an unaddressed question | owner |

### reports/outsider
| Item | Status |
|---|---|
| item id reused after removal: a new item with the same text gets the old one's content or sense | **owner** (real; but re-using it is right when the same thing is picked up again) |
| O(n²) observability; dead fetch; underscore import | harmless |
| no observation when an item goes into a closed container | harmless (current view is derived) |
| test gaps (reveal/hide container, realize, fuzzy gating, expiries, failure block) | harmless (test gap) |
| extractor sees unaware state | harmless (known residual risk) |
| expiry stamped at step end; loose container match | harmless |
| separate read-intent call; reader language unchecked | owner |
| failed read told to the narrator as "found nothing" | fixed |
| no notice when a sense is gained; realize from being told | new |
| pocket item grants its sense | done (worn only) |
| canon deferral limits (who is held, travel time) | owner |
| machine-specific paths in scripts; FTS-only canon, guessed times | harmless |

## Left open (found on the way)
- The name mask needs the whole name: «Роше» alone for «Вернон Роше», or «Горана» for a two-word
  name, is not masked. Which words of a name count (titles like «Сержант») is a design choice.
- `test_app.py::test_interrupt_during_narration_cuts_narration_only` polls a short phase the same
  way the fixed test did; not reproduced.

## Proposed edits (not made)
- HANDOFF: drop the known flake and the `HARNESS_CANON_DB` failure; «Зоска» and "records say the
  player" are fixed.
- assumptions.md: add "records name the player character; retrieval masks it; rumours say the
  stranger" and "character names are normalised for soft sign, apostrophe and г/ґ".
