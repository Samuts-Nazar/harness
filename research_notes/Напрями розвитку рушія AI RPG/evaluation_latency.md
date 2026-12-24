# Automatic evaluation of long AI role-play; latency and prompt cost

Date: 2026-12-24. Read-only research; no paid calls. Labels used below: **[read]** = opened the source text or a part of it; **[abstract]** = abstract only; **[snippet]** = search-result summary only (treat numbers as unverified); **[repo]** = measured or written in this repository. **NEW** = dated 2026-10 or later; **older** = before October; **known** = already in `reports/`. Direct fetch of arxiv.org and openrouter.ai is blocked in this session's network settings, so web pages other than Hugging Face paper mirrors were seen only as search summaries.

## 1. Simulated players and automatic playtesting

### Takeaway
A simulated player is useful for finding crashes, leaks, contradictions and stalls, and for producing identical situations to compare two versions. It is not a measure of fun: LLM users are more cooperative, more uniform and rate more positively than people.

### Cited Findings
- First full comparison of 31 LLM user simulators against 451 real participants (165 tasks): simulators are "excessively cooperative, stylistically uniform", lack realistic frustration or ambiguity, inflate success above the human baseline, and give uniformly more positive feedback; a stronger model is not a more faithful simulator. Preprint, 2026-03, older, not in earlier reports [abstract]. Domain is task agents, not fiction. — [arXiv 2603.11245](https://arxiv.org/abs/2603.11245)
- NCP-Bench (ICML 2026 per search listing): an adversarial player agent against a narrator, with an automatic check of facts, commitments and player-input conflicts after every response; a confirmed conflict ends the run. Best model (GPT-5.2) survives 20 turns in 42% of runs; fact-conflict rates 40-68% by model. Preprint/conference, 2026-08, known (18A) [read: abstract and results section]. — [arXiv 2608.08160](https://arxiv.org/html/2608.08160), [code](https://github.com/NLP2CT/NCP-Bench)
- A multi-agent stress test with six escalating attack strategies lowers role-play robustness scores by 0.17-0.20 compared with a single strategy; "authority challenge" and "emotional manipulation" were strongest; its automated judge agreed with people at r=0.82, Fleiss κ=0.71. Small student-conference preprint, 3 personas, 2026-08, older [abstract]; weak evidence. — [arXiv 2608.03166](https://arxiv.org/abs/2608.03166)
- A 2026 game-AI survey names three ways automated playtesting fails: the agent misses states, the judge misreads behaviour, or the sampled players do not represent the audience. [snippet] — [arXiv 2609.16679](https://arxiv.org/pdf/2609.16679)
- [repo] `tests/soak.py` already drives thousands of random offline turns with invariants; it uses a scripted model, so it says nothing about prose or behaviour quality (`reports/hardening/soak.md`).

### Inferences
- What this engine lacks is not a player model but **fixed situations**: the same 20-30 player inputs from saved campaign states, run through old and new code. A scripted input list costs nothing to write once and removes simulator noise from comparisons. An LLM player adds variance to both arms.
- If an LLM player is used at all, use it only as a "probe generator": several fixed hostile styles (lies, claims of authority, unaddressed question, silence, leaving mid-talk, asking about things nobody present can know). Its transcripts feed the code checks, never a score.

### Gaps
- No study found that measures whether simulated-player scores predict real player enjoyment in open-ended role-play.
- Simulator behaviour in Ukrainian: nothing found.

## 2. LLM judges, pairwise vs rubric, and code checks

### Takeaway
An LLM judge is trustworthy here only for narrow, checkable yes/no questions that have been validated against the owner's own labels; open "which is better prose" judging of creative and role-play text is weak. Agreement is a property of the judge plus the particular humans, so published kappa values do not transfer to one Ukrainian-speaking player.

### Cited Findings
- "Agreement With Humans Is Not a Property of the Judge" (NeurIPS 2026): the measured agreement depends on which human panel is used; a three-expert panel predicts crowd labels no better than the judge; scaling the judge 0.5B→32B raises expert agreement by +0.42 and crowd agreement by +0.01. NEW (2026-11) [snippet of NeurIPS abstract]. — [NeurIPS page](https://neurips.cc/virtual/2026/161267), [arXiv 2611.39969](https://arxiv.org/pdf/2611.39969)
- Human ratings vs automatic measures on short stories (11 creativity dimensions): LLM judges systematically prefer AI-written stories; common automatic metrics have near-zero correlation with people. Preprint, 2026-08, older, new to this project [abstract]. — [arXiv 2608.23705](https://arxiv.org/abs/2608.23705)
- PersonaEval: at identifying who is speaking in human-written dialogue, the best LLM evaluators reach about 69% against 90.8% for people; the authors argue role-play judging rests on this. 2025-08, older, new to this project [abstract]. Judges tested are pre-2026 models. — [arXiv 2508.10014](https://arxiv.org/abs/2508.10014)
- Length bias: in a multi-turn dialogue benchmark LLM judges favoured longer replies by +17.3% against +12.9% for people (speech benchmark; MTalk-Bench, 2025) [snippet]. — [arXiv 2508.18240](https://arxiv.org/pdf/2508.18240)
- Rubric-based judging also carries significant model-specific position bias (six judges, four datasets; Findings EMNLP 2026) [snippet]. — [ACL Anthology](https://aclanthology.org/2026.findings-emnlp.1444.pdf)
- In multi-party social dialogue, human-LLM judge agreement was near random over 150 pairwise comparisons and judges almost never said they were unsure (ACL 2026) [snippet]. — [ACL Anthology](https://aclanthology.org/2026.acl-long.2006.pdf)
- A role-play study reports the opposite: strong alignment of a Gemini 2.0 Flash judge with people on zero-shot pairwise preference, and pairwise beating pointwise scoring (2025) [snippet]. **The sources conflict.** — [arXiv 2509.17694](https://arxiv.org/html/2509.17694v2)
- Multi-judge consensus can reduce alignment with people; a single judge aligned best (2026-08) [snippet]. — [arXiv 2608.30373](https://arxiv.org/abs/2608.30373)
- Known from 18A/21A: position bias flips about a third of verdicts; judges over-credit without a reference answer; hivemind/repetition findings. — `reports/research/18A_infrastructure.md`, `21A_decisions.md`
- [repo] Known measured failure of a narrow judge in this engine: the "unknown claim" check rejected lines at suspicion 0.97-0.99 in 8 of 17 turns and then showed the least suspicious one (`reports/ui/2026-10-22_smoke_live.md`). The judge is used live but its precision on real lines is not measured.

### Inferences
- What to automate as **code checks** (free, deterministic, run on every saved transcript). `harness/evalkit/checks.py` already has isolation, fact survival, canon drift and metaphor; add counters for: (a) fallback/canned lines and `npc_line_rejected` per 100 turns; (b) share of player questions that got no reply from anyone (unaddressed or addressed); (c) repeated 4-6-gram phrases and motifs across turns (the current repetition index, 0.12-0.25, missed obvious repeats per the smoke report); (d) turns where the narrator writes the player character's actions; (e) names unknown to the player appearing in the panel/page; (f) Latin/Russian letters; (g) reply length distribution; (h) model calls, tokens, first-word time, cache hit share. I found no study showing that any of these correlate with enjoyment; they are **defect rates**, which is what they should be read as.
- Judge use that is defensible: one yes/no question per defect ("does this line answer the question asked?", "does this contradict fact X?"), with the fact as reference. Validate each on 40-60 lines the owner labels once; `checks.agreement()` and `Labelled` already exist for this. Report precision and recall, not percentage agreement (chance-uncorrected agreement overstates judges — [arXiv 2606.19544](https://arxiv.org/html/2606.19544v1), snippet).
- Do NOT build: a numeric "quality score" from an LLM rubric; a judge that is the same model as the writer; panels of several judges; using the judge's prose preference to pick the narrator model (the owner's blind grades in `reports/human_ab/` are the right instrument).
- The owner distrusts OpenAI models, but `app/stacks.py` live stack documents "luna" as the escalation judge (docstring; actual IDs in `harness/policy.py`) — worth confirming which model currently judges.

### Gaps
- No reliability data found for any judge on Ukrainian role-play prose, or for the cheap decision models (d1-ultra, Jev) on literary questions.
- No study found linking simple code metrics to human enjoyment of role-play.

## 3. Benchmarks for long interactive fiction, consistency, knowledge, agency

### Takeaway
No benchmark can be run as-is to say whether this engine got better: they test a bare model, mostly in English. Their **protocols** are reusable almost free; NCP-Bench's commitment audit is the closest fit.

### Cited Findings
- NCP-Bench: 100 environments from movie synopses, each with initial facts, a trajectory and commitments checked every turn (see §1). Running it calls a narrator model and an evaluator per turn. [read] — [GitHub](https://github.com/NLP2CT/NCP-Bench)
- Anchor audit of AI companions (2,008 conversations, 27 personas): trajectory (history) recall averages 44.4%, user-state recall near four-option chance, and no tested memory or context condition consistently fixes it; questionnaire-style persona checks disagree with turn-level behaviour and depend on the judge. Salesforce preprint, 2026-07, older, new to this project [abstract]. — [arXiv 2607.28818](https://arxiv.org/abs/2607.28818)
- Persona dialogues over 100 rounds: persona fidelity, instruction following and safety behaviour all change with length; fidelity decays toward no-persona behaviour, more in goal-oriented talk. Seven models; preprint 2025-12, older [read: abstract and intro]. Gives a protocol: put the same probe after N turns of history. — [arXiv 2512.12775](https://arxiv.org/html/2512.12775v1)
- PHASE-Tree (character-state evolution benchmark, 2026-08), RoleBreak (long spoken role-play, 2026-09), RPGBench (LLM as game engine, 2025-02): found by title and description only, not read. — [2608.06975](https://arxiv.org/abs/2608.06975), [2609.16614](https://arxiv.org/abs/2609.16614), [2502.00595](https://arxiv.org/abs/2502.00595)
- Known: TimeChara (point-in-time knowledge), CoSER, LifeChoice, CharMap/CDT — `reports/research/18B_design.md`, `21A_decisions.md`.

### Inferences
- Copy two protocols into `evalkit`, using our own saved campaigns: (1) **commitment audit** — after a session, 10-20 written facts/promises, checked at the end by code where state holds them and by one judge question otherwise (extends `check_survival`); (2) **probe after history** — the same 15 NPC probes (what do you know about X, who am I, what did I promise) asked at turn 5 and at turn 100 of a saved session; difference = drift from prompt growth. Cost: a few US cents per run at the measured $0.0013 per turn (`reports/cost/SUMMARY.md`).
- Player agency: the code check (d) above plus a fixed set of "impossible / risky" inputs with expected verdict class for the outcome judge. That set is a free regression test with recorded judge answers.
- Do NOT spend time porting NCP-Bench or any English benchmark: it would rank models, not this engine.

### Gaps
- I found no benchmark for player agency as a separate measure, and none for Ukrainian long role-play.
- Licences and run costs of the benchmarks above were not checked.

## 4. Small-sample statistics and prompt regression testing

### Takeaway
One rater can detect only large differences: about 23 decisive pairs for a change preferred 80% of the time, about 54 for 70%, about 210 for 60%. Use blind paired comparisons on identical states for large changes, and code defect rates for small ones.

### Cited Findings
- Computed here (exact two-sided sign test, α=0.05, ties dropped, 80% power): preference 60% → 210 decisive pairs; 65% → 92; 70% → 54; 80% → 23; 90% → 12. With 20 pairs a result counts only at ≥15 of 20 wins; with 30 pairs ≥21; with 6 pairs only 6 of 6. These are my own calculation, not a source.
- Typical human-rating designs in NLP are underpowered for small model differences; significant results from small samples exaggerate the effect (Card et al., 2020, peer reviewed) [abstract]. — [arXiv 2010.06595](https://arxiv.org/abs/2010.06595)
- Paired designs on shared prompts are the efficient choice; with few discordant pairs use exact/mid-p McNemar (ICML 2026) [snippet]. — [ICML page](https://icml.cc/virtual/2026/80066)
- A 2026 toolkit and study ("evalstats") on calibrated inference for small-sample AI evaluation exists; only a search summary seen. — [arXiv 2609.35815](https://arxiv.org/pdf/2609.35815)
- Prediction-powered inference combines many judge labels with few human labels to tighten intervals (e.g. 2026-09 work) [description only]. — [arXiv 2609.32006](https://arxiv.org/abs/2609.32006)
- [repo] `evalkit` records and replays model calls; any prompt change shows as a replay miss. That tests code determinism, not whether a new prompt is better.

### Inferences
- A workable procedure for one person, about 15 minutes per check:
  1. Freeze 25-30 "moments": saved campaign state plus one player input, covering known pains (two NPCs, unaddressed question, someone lies, something the NPC cannot know, combat, long silence, late-campaign state).
  2. Run old and new on each (cost well under $0.10 at cheap-model prices; my estimate from $0.0013/turn).
  3. Code checks first: any new leak, fallback or player-character action = fail, no human needed.
  4. Show the pairs blind, random side, three buttons (A / B / same). The page `app/static/human_ab.html` already exists and can be adapted.
  5. Accept only on the thresholds above; otherwise record "no visible difference" and keep the simpler variant.
- Add a few A/A pairs (same version twice) once, to see how often the owner "prefers" one by noise.
- Do not regenerate several samples per moment and count them as independent evidence of the same moment; more **moments** is what adds power.
- Do not use prediction-powered inference yet: it needs a judge validated on the owner's preferences, which does not exist.
- Real play is the other data source: a one-tap "bad turn" mark with a reason (the existing "model error" button nearly does this) gives a defect rate per 100 turns per version at zero extra effort. Not powered for small differences either.

### Gaps
- The owner's tie rate and self-consistency are unknown; thresholds assume independent pairs.

## 5. Latency: getting the first word under about 5 s

### Takeaway
The repository's own data says the delay is mostly **sequential judgments plus waiting for whole, checked texts**, not one slow model. Instrument the stages first, then run judgments concurrently/speculatively, stream the first NPC or narrator sentence with a per-sentence check, and cap tail latency; caching saves money far more than seconds here.

### Cited Findings
Repository measurements (the strongest evidence available):
- [repo] 2026-10-22 live smoke, 17 turns: first word median 11.4 s (3.9-61.7). Model calls in the log were only 0.5-3 s per NPC and 1-9 s for the narrator; the other 5-10 s are sequential decision-model judgments (up to 15 per turn, 8 escalated to an LLM) that are missing from the call log. One NPC call took 47.8 s. — `reports/ui/2026-10-22_smoke_live.md`. Predates later changes (20 s fast-lane timeout `harness/settings.py:14`, living mode).
- [repo] Living-mode measurement: first word median 4.3-7.6 s in an inn, 10-12 s in larger scenes, against 10.5-11.3 s classic, largely because narration was skipped on 25 of 40 turns. — `reports/dialogue/SUMMARY.md`. So under 5 s is already reached on some turns.
- [repo] The engine never calls `provider.stream` (the only use of `.stream(` in `harness/`+`app/` outside tests is the pass-through wrapper `app/campaigns.py:128`); each text is generated whole with `complete`, checked, then replayed word by word (`harness/pipeline.py:1841`, `app/game.py:1009-1023`).
- [repo] In `Engine.turn` the player-outcome judgment (`harness/outcome.py:121`) runs before the narrator or first step is started; the slow lane of the previous turn is waited for first (`_settle_for_next_turn`).
- [repo] An NPC line that is rejected is regenerated up to 2 times before anything is shown (`check_retries=2`).

Prefix caching:
- DeepSeek caching on OpenRouter is automatic; reads cost 0.1x input, writes 1.0x [snippet]. — [OpenRouter caching guide](https://openrouter.ai/docs/guides/best-practices/prompt-caching)
- `session_id` (body field or `x-session-id`, ≤256 chars) turns on sticky routing from the first successful request; it expires after 60 minutes idle; setting `provider.order` disables stickiness; stickiness applies only where cache reads are cheaper. [snippet] The comment in `harness/providers.py:102` says "about ten idle minutes" — apparently outdated. — [same guide](https://openrouter.ai/docs/guides/best-practices/prompt-caching)
- MiMo-V2.6-Flash lists a cached-input price of $0.0028/M, so it supports caching; whether it is automatic, its minimum prefix and TTL were not found [snippet]. — [OpenRouter compare page](https://openrouter.ai/compare/xiaomi/mimo-v2.6-flash/xiaomi/mimo-v2.6-flash-mopd)
- [repo] Already done: one `session_id` per run (`app/stacks.py:240`), NPC prompt ordered slow-changing first, scene and recent talk last, glossary line at the tail (`harness/context.py`); `Spend` already counts `cached_tokens` and a hit ratio (`harness/policy.py:191-211`). Caveat in the code: within the NPC prompt, per-turn blocks (scene header with time, "just noticed", attitudes, "already said") sit before the conversation, so the reusable prefix ends at the scene header.

Provider speed (volatile):
- Four providers serve MiMo-V2.6-Flash; a model-page snapshot (~3 months old) gave latency/throughput of Inworld 0.58 s / 46 tok/s, Featherless 0.94 s / 194 tok/s, Xiaomi 2.03 s / 33 tok/s, DeepInfra 4.14 s / 45 tok/s (91% uptime). Comparison pages of other dates give p50 latency from 0.36 to 6.23 s and throughput 22-88 tok/s. **Conflicting; not reliable numbers, only a sign that provider choice matters.** [snippet] — [OpenRouter model page](https://openrouter.ai/xiaomi/mimo-v2.6-flash)

Speculation and precomputing:
- On-device voice agent: starting predicted tool calls while the user still speaks cut median time to first audio 5.79→4.60 s, with validation and serial fallback. Preprint, Qualcomm, NEW 2026-10 [read: abstract]. — [arXiv 2610.07641](https://arxiv.org/abs/2610.07641)
- "Answering While You Type" (2026-10, NEW): begin answering a partial request and revise as input arrives; analyses when it helps at all. Method needs control of model decoding, not available through an API; numbers not seen. [snippet] — [arXiv 2610.26296](https://arxiv.org/pdf/2610.26296)
- Endpoint anticipation in spoken dialogue: about 505 ms average gain at +28.4% speculative compute [snippet]. — [arXiv 2606.13450](https://arxiv.org/html/2606.13450)
- LiveKit (vendor docs) starts the LLM on a partial transcript by default and warns it does not always reduce latency [snippet]. — [LiveKit blog](https://livekit.com/blog/understand-and-improve-agent-latency)
- Known: speculative prefetch of next action, up to 55% prediction accuracy and 20% latency cut (ICLR 2026); Hidden Door's fast/slow lanes (2026-10-16). — `reports/research/18A_infrastructure.md`, [Hidden Door](https://www.hiddendoor.co/blog/fast-slow-architecture-latency-turn-based-narrative)

### Inferences
Ordered by expected gain per unit of work (all gains are **guesses** until measured):
1. **Per-stage timing** in the dev view: start/end of every judgment, narrator, check, NPC line, check, plus cached_tokens and provider name per call. Touches `harness/pipeline.py`, `judge.py`, `providers.py`. Gain 0 s by itself; cost small; without it everything else is blind. Test: 20 live turns, a few cents.
2. **Run independent judgments concurrently and start the writer speculatively.** Launch the narrator/first step under the "not a risky attempt" assumption in parallel with `outcome_attempt`; discard if the judge says it is an attempt. Batch turn_move/turn_wait/turn_duration/outcome into one call where they share state (decisions.md already asks for batching). Guess: 2-5 s on the median turn; cost: wasted narrator calls on action turns (~$0.0001 each); risk: thread/ordering bugs — `soak.py --mode game` is the test.
3. **Stream sentence by sentence with the cheap code checks per sentence** (name leak, foreign script, speaking for the player), and run the judge check on sentence 1 before showing it, the rest while the player reads. Guess: saves most of the generation time of the first text (roughly 1-5 s), more on providers with slow tok/s. Cost: real work (`providers.stream` exists; delivery, interruption and regeneration logic must change). Quality risk: a later sentence can be rejected after the first was seen — "said means delivered" forbids retracting, so a rejected tail must be cut or regenerated as a continuation. This is the main trade-off; try the narrator first (fewer leak consequences than NPC lines).
4. **Never block the screen on a failed check**: the data shows triple-rejected lines cost +3-5 s and were shown anyway. Calibrate `unknown_claim` on labelled lines (§2) or lower the retry count to 1. Gain 3-5 s on affected turns; quality may improve too.
5. **Tail latency**: the 20 s cut-off is far above a 5 s goal. A hedged second request (same or other provider) when no first token after ~4 s costs only on slow calls; requires streaming to detect the first token. Also test OpenRouter's latency/throughput provider sorting against `session_id` stickiness (explicit `provider.order` disables stickiness; sorting may hurt cache hits).
6. **Show something true immediately**: code can render the judged action result or a scene/time line at once. Cheap, but it is interface, not speed; do not use canned filler phrases — the owner already rejects repetition.
7. **Precompute while the player reads/types**: safe items are state-only work (derive NPC memory, build prompts, scene director candidates, warm the cache by sending the stable prefix). Speculative full replies to predicted inputs are poor value for free-form Ukrainian text: predictions will rarely match. Do NOT build that.
- Small-model first sentence then a larger model: do NOT. The writer is already a flash-class model, two models change voice mid-paragraph, and I found no measured study of it (only vendor estimates of 200-400 ms routing gains — [snippet](https://www.assemblyai.com/blog/the-voice-ai-stack-for-building-agents)).
- Caching: keep stable material first (move volatile NPC blocks after the conversation-independent ones — a few lines in `context.py`, needs A/B on quality since order affects behaviour). Expect mainly cost savings; with prompts of ~2-3k tokens the time saved on input processing is likely small (guess).
- `docs/decisions.md` says "Quality beats latency"; items 2, 4, 1 do not trade quality, item 3 does somewhat.

### Gaps
- No measured time-to-first-token per provider for the chosen models; openrouter.ai unreachable from here, so live endpoint data was not read.
- Current stage timings after the October-December changes do not exist.
- No published measurement of sentence-level checked streaming quality loss.

## 6. Prompt growth: how long should an NPC prompt be?

### Takeaway
Long prompts and long histories degrade role fidelity and recall, and no memory trick fully fixes it, so bound the NPC prompt by retrieval and budget rather than summarising the whole past. There is no research-backed "right length"; set a budget and verify it with the probe-after-history test.

### Cited Findings
- Fidelity decays with dialogue length toward default model behaviour (§3) [read]. — [arXiv 2512.12775](https://arxiv.org/html/2512.12775v1)
- Chroma's 2025 "context rot" report: 18 frontier models all degrade as input grows, even on simple retrieval, well before the window limit; no role-play data. Vendor report, older, seen via search summary only. — [summary](https://www.tinyfish.ai/blog/context-rot)
- Companion audit: no tested context condition or memory consistently solves long-horizon recall (§3) [abstract]. — [arXiv 2607.28818](https://arxiv.org/abs/2607.28818)
- "The Complexity Trap" (NeurIPS 2025 workshop/listing): dropping old tool outputs ("observation masking") matched or beat LLM summarisation at half the raw cost in coding agents; a hybrid cut a further 7-11%. Coding domain, not fiction. [snippet] — [arXiv 2508.21433](https://arxiv.org/abs/2508.21433)
- Known (18A): curated-summary memory fell from 96% to 72% by week nine while a provenance-typed graph rose to 90%; structured stores beat embedding retrieval on task success. — `reports/research/18A_infrastructure.md`
- [repo] Short real scenes: narrator ~1.7k and NPC ~2.7k input tokens, plateauing with the 10-event history cap; knowledge/fact lists are uncapped (`reports/cost/SUMMARY.md`). Synthetic stress sessions reached a 104,470-character NPC prompt (`reports/hardening/soak.md`); real long play is unmeasured. In `character_view`, "What you know" adds every record in `mem.knows` with no cap (`harness/context.py`).

### Inferences
- Give each NPC prompt section a budget in code and fill "What you know" by: things about people present and the current topic (FTS, already available), recent records, high-notability records, then nothing. Never delete records; it is a view. A starting budget of roughly 12-16k characters (about 2.5-3x today's short-scene NPC prompt) is **my guess**, to be tuned with the probe test.
- Do NOT add rolling LLM summaries as memory: a summary mixes what the NPC witnessed with what it heard, which threatens the isolation guarantee, costs calls, and has weak evidence. If anything, a per-scene one-line digest stored as a record with origin links (rollback-safe).
- Cheap measurement first: log NPC prompt length per turn in real play and print the five largest sections.

### Gaps
- No study found giving an optimal persona/knowledge prompt length for role-play, or testing MiMo-V2.6-Flash or comparable models on long Ukrainian prompts.

### Ranked top 5 for this topic
1. **Stage timing and provider/cache logging** (§5.1) — small work, prerequisite for latency; also gives free defect and cost rates.
2. **Regression set of 25-30 frozen moments + code defect counters + blind A/B/same page** (§2, §4) — the cheap trustworthy "better or worse"; reuses `evalkit` and `human_ab.html`.
3. **Parallel and speculative judgments before the first word, and fix the over-rejecting line check** (§5.2, §5.4) — the largest expected latency gain without quality loss (guess: several seconds).
4. **Checked sentence streaming with a tail-latency hedge** (§5.3, §5.5) — needed to stay reliably under 5 s; the most code and a real trade-off.
5. **Section budgets for the NPC prompt, verified by probe-after-history** (§6) — bounds cost and drift without new memory machinery.

Not worth doing now: LLM rubric quality scores; LLM-player "enjoyment" evaluation; porting benchmarks; small-then-large model splicing; speculative full replies to predicted player input; rolling summaries.

### What I could not check
Live OpenRouter endpoint data and provider docs (host blocked); full text of most 2026 judge papers and of the statistics toolkit (search summaries only); any current latency measurement of this engine; anything about Ukrainian-language judging; whether later commits already changed the judgment ordering beyond what I read in `Engine.turn`. No live model was called, so every latency gain above is an estimate.
