# Hardening: unseen narration and failed turns in a world

Offline only: fake provider and fake judge; no live model was used. Every fix has a test that was
run and seen failing on the old code, and landed on `hardening` with a green suite. The change to
`app.js` was checked with the node client tests, not in a real browser.

## Fixed

| Symptom and cause | Tests | Fix commit subject | Severity |
|---|---|---|---|
| Narration the player cut off was stored whole. The extractor, NPCs, director, later prompts, memory files, turn report and final chronicle used it, and people it brought in after the cut stayed in the scene. The app never told the engine how much was delivered | `tests/test_hardening_unseen.py`, `app/tests/test_app_hardening_unseen.py` | Narration the player cut off was never said... | high |
| A failed turn in a world campaign kept its trip or wait: clock, place, people, timed effects, canon events, news. The engine undid only the scene turn's own events (the suspicion is confirmed) | `tests/test_hardening_world_failure.py` | A failed turn in a world gives back its trip... | high |
| After a failed turn the page still showed the later clock and the people met in that turn | `app/tests/test_app_hardening_failed_turn.py` | App: a failed turn puts the clock and the people on the page back | medium |
| One press of ✋ also hid every later passage of the same turn, such as how an attack on the player ended | `a_cut_ends_one_passage_not_the_next_one_of_the_turn` | The interrupt button cuts the passage being told... | medium |

## How a cut works now

- `on_narration` returns the number of words delivered (`None`: all of them).
- After a cut the whole-text narration event and its listed actions are rolled back. A new event
  holds the delivered words (`interrupted: true`), or there is none if no word was delivered.
- The director, the actions list and the NPC lines are prepared again from the delivered text.
- If the player typed a new turn over the narration, nobody is asked to speak.
- A person the narration brought in stays only if the delivered part shows them. One yes/no
  judgment decides; without a judge, code looks for their name or look in the text.
- The same applies to the paragraph that resolves an NPC's act and to the narration written after an
  empty exchange.
- The player's own acts and the judged outcome stay, including a death.
- The slow lane starts after delivery, so it only ever gets the delivered text.
- The debug journal lists only events that stand. The cut text is in the engine notes
  (`narration_cut`), for debugging only.

## Decisions taken

- No "interrupted" record is written for narration: the decision names an interrupted character.
- A cut costs one cheap actions call, a new director step and NPC line if the scene goes on, and one
  judgment if somebody had come in. The old answers had read the unseen text.
- Old campaigns are not rewritten. Their page and final chronicle show the part that was seen
  (from `shown_narration.json`, which is no longer written). Facts already extracted from an unseen
  part stay.
- A failed turn also removes places added to the map only for a canon event of that turn.
- What a canon person knows from their own life, judged during a failed turn, is kept. It is stored
  outside the event log and says nothing about the turn.

## Left open

- If the player cuts the narration of an attempt that failed or killed him, the outcome stands but
  the page does not say so by itself. The chronicle does. Showing it needs a design choice.
- A cut in the middle of a sentence stays in the log and the prompts as a broken sentence.
