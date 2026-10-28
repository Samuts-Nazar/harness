# Lite harness (spike, 2026-10-28)

A minimal alternative to the full engine: two model calls per turn, plain-text records, no special rules.
The start is the player's first message; nothing is scripted.

## Run
    cd /home/cock/projects/harness-lite
    nix develop --command python -m lite --character ~/Downloads/nazar_ellander_ready.yaml \
        --folder lite/sessions/nazar --host 0.0.0.0 --budget 0.5
Open `http://127.0.0.1:8766/` (phone: `http://<laptop ip>:8766/`). The session continues from its folder. `.env` with
OPENROUTER_API_KEY is needed (a symlink to the main checkout's `.env` is in this worktree). `--local` uses the local
llama.cpp server (docs/local-llm.md) but the user does not want a local lite; hosted is the default.
Models: decision + records `deepseek/deepseek-v4.1-flash-1017`, narrator `xiaomi/mimo-v2.6-pro` (`--narrator` to change).

## Per turn
1. **Decision call** (small model, JSON): outcome of the action (works/partly/fails/none, p, reason), who speaks, who is present,
   what the world does, the time, and the **records of the previous passage** (the recorder is folded into it).
2. **Narrator call** (streams): rules (`lite/rules.md`) + `worlds/witcher/style.md` + the character card + retrieved records
   + the last 6 turns verbatim + the judgment.
Records live in `lite/sessions/<name>/lite.db` (SQLite, FTS5); retrieval = stem search over the action and the names present,
plus the 3 newest. No summarising.

## Measured (hosted, 4 turns, before folding the recorder into the decision call)
About $0.0013 to $0.0023 a turn ($0.0007 to $0.0016 narrator, $0.0003 decision, $0.0003 recorder); first word 9–14 s, whole
turn 27–38 s. The folded version (2 calls) was not benchmarked: the run was stopped. `/api/cost` shows the running totals.
Benchmark script idea: play 5 fixed actions through `Lite.turn` and print the cost per step (`Lite.stats`).

## Open / ideas (none decided)
- Compare narrator `mimo-v2.6-flash` (cheaper) with `-pro` by the user's own taste, not by agent grading.
- Trim `worlds/witcher/style.md` in the narrator prompt (6 KB) if cost or latency matters; prompt caching already hits about half the tokens.
- Records say «Гравець» instead of the character's name; pass the name into the decision prompt.
- If the player's first message does not name Yennefer, the model invents the woman; naming her works better.
- Not built on purpose: item ids, awareness filters, canon store, regenerate/options/compress buttons.
