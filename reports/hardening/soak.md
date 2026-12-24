# Hardening: long random offline sessions

`tests/soak.py` plays random turns, interruptions, cuts, model errors, challenges, direct state changes,
world steps and reopens against a scripted provider and judge that also give broken outputs and
failures, and checks invariants after every step. `tests/test_soak.py` is the short version in the
normal suite. The agent that wrote it was stopped by a usage limit before its report; the lead ran the final
sessions below and wrote this file.

    python -m tests.soak --seed 811 --turns 300 --start vizima
    python -m tests.soak --seed 801 --turns 200 --start vizima --mode game

## Runs (no violation in any of them)

| Code | Mode | Seeds | Turns |
|---|---|---|---|
| 864426e | engine, all 4 starts | 200-219 (20) | 20 x 300 = 6000 |
| 64b911f | engine, all 4 starts, judge errors 1% | 701, 703, 705, 707 | 4 x 150 = 600 |
| 64b911f | engine, all 4 starts, judge errors 1% | 811-814 | 4 x 300 = 1200 |
| 64b911f | app Game (threads), all 4 starts, judge errors 1% | 700, 702, 704, 706 | 4 x 100 = 400 |
| 64b911f | app Game (threads), all 4 starts, judge errors 1% | 801-804 | 4 x 200 = 800 |

The first 20 sessions held 9272 steps: 1216 live interruptions, 811 cut attempts (650 of them rightly
refused: the line was no longer the last thing the world did), 627 model errors, 612 challenges, 514 world
steps, 395 state changes, 313 reopens, and 320 scripted provider failures, all handled without leaving half a turn.

## Checked after every step

No live record derives from a rolled-back one; a second engine opened on the same log has the same state,
facts and relations; planted random markers (secrets, private reads, unaware state, unsaid text) reach only prompts
of those who had a channel; unlearned names stay out of prompts; the clock does not go back except by rollback; items are
in one valid place; the page after a reopen matches the page before; no stuck flags, no piling
database connections, no uncaught exceptions.

## Found by the soak and fixed

- "Do not report an earlier turn's failed records as the next turn's failure" (medium): in a world the
  next, successful turn was undone and the clock went back.
- "Decode each event row once" and "Read the log once when the memory files are rewritten": per-turn
  time on a long history.
- "One item id is one item" was reproduced by seed 502 (fixed in round 3).

## Growth, measured but not asserted

A turn in the last quarter of a 300-turn session takes 2.4 to 8 times as long as in the second quarter (engine
time only, on a busy machine). In absolute terms it is about 0.1-0.2 s at turn 300 (see
`review3.md`), small beside a model call, but it keeps growing with the log. The largest prompts grow by up
to about 4 times between the same quarters, unevenly.
The largest NPC prompt of seed 811 was 104,470 characters (seed 812: 71,061; narrator 77,814). The soak feeds
very long texts on purpose, so real play should be lower, but the size was not measured on real play.

## Not covered

- A judge failure always counts as a graceful outcome. A refused cut is only counted.
- Rolled-back events not being linked again are caught only with higher fault rates (see `review2.md`).
- No HTTP layer, no browser, no real model output, no real canon store. The death option was not used in
  these runs.
- Game mode uses threads, so a seed repeats the operations but not the exact timing.
