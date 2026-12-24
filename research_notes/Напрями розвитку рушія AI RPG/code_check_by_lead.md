# Claims about our own code, checked by the lead in the source (2026-12-24, branch hardening 1d968a7)

Confirmed by reading (not by a live run):
- Nothing in harness/ or app/ consumes a provider stream: only `complete()` is used; `_deliver` and
  `_stream_narration` replay a finished text word by word. So the first word waits for the whole text and its checks.
- Default pace is 0.25 s per word (`app/__main__.py --pace`): a 130-word narration takes about 33 s to show
  unless the player taps to skip. Separate from the first-word wait.
- `context.py knowledge_lines` renders every item of `mem.knows` with no cap; the narrator takes all campaign facts the
  player character can know, no cap. Dialogue history (10) and portrait (260 words) are capped.
- No supersession of old facts by new ones anywhere (grep: only canon-event retirement).
- `director.py`: `speaker_questions` (classic mode) DOES cover "not addressing anyone, choose whoever would naturally
  react". `next_floor_questions` (living mode, used by the app) covers a line aimed at the player or at another
  character, but says nothing about a question to the whole room. So the gap exists only in the living mode.
- `outcome.py`: options in the order works/partly/fails; an unknown verdict for the player's attempt becomes "works", for
  an act against the player becomes "fails" (both in the player's favour); if the judge is unavailable there is no outcome.
  Since the hardening work a malformed judge answer raises JudgeError, so the "unknown verdict" default is rarely reached.
- `world.py`: off-screen "worked on their own business" is the bare text.
- Escalation judge default is `openai/gpt-6-luna` (policy.py DEFAULT_JUDGE_LLM, fallback deepseek): the owner distrusts
  OpenAI models, so they should be told. It was chosen by measurement (95.8% on our cases, docs/tools.md).

Caution about the 2026-10-22 smoke timings (first word median 11.4 s, 5-10 s of it judgments; rejected lines shown
anyway): they were taken BEFORE the fixes of that same evening (20 s timeout with fallback, judge p_yes misread that made the check
reject almost every line; HANDOFF "2026-10-22 evening"). The later live check says first word 8-32 s (2026-10-26/27) and 7-22 s.
There is NO timing breakdown on current code. "The line check over-rejects" is therefore not an established current fact;
measure first.
