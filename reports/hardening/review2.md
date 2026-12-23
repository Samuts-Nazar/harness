# Independent review: app, canon, providers, generators, eval kit, soak

Range 0caf9bf..68ef193, plus the later 552606f, which changes the same app code. Offline only: the
fake provider, no paid calls. The pipeline, state and world commits are in `review1.md`.

## How it was checked

- Every in-scope diff was read against the code around it and `docs/decisions.md`.
- For 31 commits the source part was put back to the parent and the commit's own tests were run:
  in all 31 at least one test failed. Not checked this way: a9ef4e1 and b5f8a1f (test-only),
  a40a8d6 / a6e11e8 (the first is the failing test alone, the second its fix) and 552606f.
- Four existing test files were changed in the range. Two only gained tests
  (`tests/test_world.py`, `tests/test_portrait_context.py`), `client_harness.js` gained a stub
  `close()`, and `test_app_final_review.py` swapped wall-clock limits for the order of events.
  None is weaker. No test file was deleted.
- The real server was run over HTTP, and the real page in a browser: turns, reconnect in the middle
  of a turn, ✋, cut, model error, challenge, new game from both package fixtures, two pages at once,
  restart (also a kill in the middle of a turn) and reopen. The transcript, title, clock and panel
  were the same after each restart where they were compared.
- Four campaigns (inn, Vizima, both fixtures) made and played with the code of 0caf9bf open in the
  new code with the same transcript, panel, clock and people, and take another turn. Both bundled
  packages start and reopen.

## Commits judged

| Commits | Verdict |
|---|---|
| a9ef4e1 b5f8a1f 83350bf f80b365 a719740 1390237 | ok |
| a2723f8 3c047a2 f7d6017 049cba5 19abcb0 e01a446 e1ae337 | ok |
| eebb3e6 31657d1 4ed50a2 c1bc19c 97b9e94 a40a8d6 a6e11e8 | ok |
| 0fc08ea 0e262e6 66dfbb3 1bb27b0 c97c093 e65e26e 2a3ce95 | ok |
| 6d20c92 5a3a779 956badf 568f1f7 a7b0b17 | ok |
| 1427c04 | ok. It refuses a player «Йон Сноу» with a person «Йон», but the old code crashed on that package, so no working package was lost |
| f6de0a6 | ok, see concern 2. It also hid turn failures from the soak (fixed) |
| 420e6e6 | fixed: two holes (bugs 1 and 2) |
| 68ef193 (soak) | fixed: too loose, see below |
| 552606f | ok by reading and by the soak; one interaction with the soak (fixed) |

Regressions for the player: none found.

## Bugs fixed

1. **High.** When the speech check refused a narration and it was written again, the page kept the
   event id of the refused draft. «Помилка моделі» on it was refused, a rating was stored under a
   dead event, and the cut mark went to the wrong event. Older than this round. (74a0a09)
2. **Low.** A cut narration showed its full text after a failed correction and a reopen. (525610b)
3. **Medium.** The server never stopped while a page was open: it waited for the event stream,
   which has no end. A restart needed a kill. Older than this round. It now waits two seconds.
   (62eda20)

## Soak

Deliberate breakages, first with the original soak. It caught a broken name mask. It missed: every
challenge raising an error, a lost last word of each narration, a lost cut note, and rolled-back
events not being linked again. A failure in the page views was caught only by luck.

Now (3fea4c7, 6d35fe2) narration is compared after a reopen, refused corrections count, logged
turn-thread failures count, and a narration kept as cut when nobody cut it is a violation. The last
one was needed because 552606f made the lost-word breakage consistent and so invisible again. All
of the breakages above are caught except the unlinked events, which need higher fault rates
(`faults=0.12, judge_errors=0.05`) than the default. Unbroken code passes: 12 game sessions of 40
turns with the final soak; 4 engine sessions of 40 turns just before its last edit, which touches
only game mode.

Still loose: a judge error always counts as graceful, a refused cut is only counted, translator
prompts are not checked for names, and there is no HTTP or event-stream layer.

## Open concerns for the owner

1. Stopping the server while the slow lane runs (just after a reply) probably loses that turn's
   facts: nothing in the app waits for it on exit. From reading, not reproduced. The safe habit is
   to wait a few seconds after a reply before stopping.
2. If the page views fail after the player is already free, the error is only logged: the page gets
   no `settled`, and no final screen if the character died. From reading, not reproduced.
3. A package that starts at a free Vizima place may name a person «Велерад» or «Фольтест», who then
   exists beside the world's own one. At a canon moment in Vizima the same name is refused, with a
   text that says the person is already in the scene, which is not always true. Older behaviour,
   left alone.
4. `app/tests/ui_check.py` passes here only with the browser path given by hand: the installed
   browser is older than the test library expects.

`style.py`, `npcgen.py`, `newgame.py` and the ingestion code were not read line by line outside the
changed parts.
