# Models per engine role: state on 2026-12-24

How to read the evidence tags (every finding was collected 2026-12-24):
- **[P]** I read the page or file itself (Hugging Face card or paper through hf_fs, GitHub through WebFetch, repo files).
- **[S]** A search-tool summary of a page I did **not** open. openrouter.ai, artificialanalysis.ai and eqbench.com are blocked in this cloud session, so **no price, context, speed or provider number here comes from a live page**. Treat every [S] price as "check against `/api/v1/models` before use". Page dates are mostly unknown.
- **[M]** Measured by this project earlier.
"New" = not in the earlier reports or docs/tools.md as far as I checked. "Known" = already there.

## Q1. What was released or repriced since 2026-10-22, within 0.60 / 2.50 USD per M?

### Takeaway
I found no newer version of the narrator/NPC model (mimo-v2.6-flash). The changes that touch the engine: DeepSeek V4.1 Flash got a 1214 checkpoint (the engine pins 1017), Perplexity has decider v1.3, Liquid has d1.1 at about half d1-ultra's price, and Qwen shipped Qwen4-35B-A3B (very cheap hosted, and runnable locally).

### Cited Findings
Models the engine uses now:
- `xiaomi/mimo-v2.6-flash` (narrator, NPC): DeepInfra $0.14/$0.28, cache read $0.0028; Inworld $0.126/$0.252, cache read $0.0027; other snapshots show $0.091–0.10 input. Snapshots list 2 or 4 providers (DeepInfra, Xiaomi, Inworld, Featherless). [S] — [OpenRouter](https://openrouter.ai/xiaomi/mimo-v2.6-flash), [snapshot page](https://openrouter.ai/xiaomi/mimo-v2.6-flash-20260921). Supports reasoning on/off and `json_schema`; the `-mopd` variant (Featherless only) has no `response_format`. [S] — [MOPD page](https://openrouter.ai/xiaomi/mimo-v2.6-flash-mopd)
- MiMo speed: Artificial Analysis "time to first answer token" Makora 8.6 s, DeepInfra 15.6 s, Xiaomi 35.6 s; the model page says 33.6 s and 39 tok/s; other aggregators say 3.0–4.1 s to first token and 31–54 tok/s. The sources conflict and use a different workload from ours (most likely with reasoning on; guess). [S] — [AA providers](https://artificialanalysis.ai/models/mimo-v2-6-flash/providers), [AA model](https://artificialanalysis.ai/models/mimo-v2-6-flash). Ours, 2026-10: mean first token 3.4 s, total 17.9 s on two-call moments [M] (reports/human_ab/README2.md).
- `deepseek/deepseek-v4.1-flash-1017` (extractor, fallbacks): a **1214** checkpoint exists (weights on HF, updated 2026-12-14) [P] — [HF](https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash-1214). Official DeepSeek rate $0.15/$0.60 off-peak, $0.30/$1.20 peak, cache hit $0.003 [S, third-party blogs] — [yottalabs](https://www.yottalabs.ai/post/deepseek-v4-1-flash-pricing-specs-v4-pro-routing-2026). OpenRouter third-party providers for 1214 span about $0.02–0.76 input and $0.10–3.04 output; batch about $0.045/$0.17 [S, pages disagree] — [1214](https://openrouter.ai/deepseek/deepseek-v4.1-flash-1214:nitro), [batch](https://openrouter.ai/deepseek/deepseek-v4.1-flash-1214:batch). The 1017 listing still appears [S] — [1017](https://openrouter.ai/deepseek/deepseek-v4.1-flash-1017:nitro).
- `openai/gpt-6-luna` (judge escalation): $0.10/$0.50, cache read $0.01, batch $0.05/$0.25; no retirement notice found. [S] — [OpenRouter](https://openrouter.ai/openai/gpt-6-luna)
- `inclusionai/ling-3.1-flash` (reader/term expansion): $0.075/$0.225, cache $0.015, shown as 75% off a $0.30/$0.90 list price, context 1M [S, snapshots conflict; our 10-02 catalog said 262k, docs/tools.md] — [OpenRouter](https://openrouter.ai/inclusionai/ling-3.1-flash). A "Ling 3.2 Flash" appears in comparison pages; price not found — [compare](https://openrouter.ai/compare/inclusionai/ling-3.1-flash/inclusionai/ling-3.2-flash). **Risk (new):** if the 75% discount ends, list price $0.30/$0.90 is still inside the limit but 4x dearer.
- `qwen/qwen3.8-omni-flash` (extractor fallback): about $0.15/$0.47; no retirement notice found. [S]

Newer or newly relevant, inside the limit:
- `qwen/qwen4-35b-a3b` (released about 2026-12-03/04; HF updated 12-08): $0.02/$0.15 (marked as a 50% promotion), DeepInfra $0.06/$0.36; 1M context; apache-2.0. [S] price — [OpenRouter Qwen](https://openrouter.ai/qwen); [P] card — [HF](https://huggingface.co/Qwen/Qwen4-35B-A3B). No hosted "Qwen4 Flash" found as released (as of 12-22) [S] — [glm5.app](https://glm5.app/blog/qwen4-release-date).
- `tencent/hy4-flash` (about 2026-11-16): between $0.0195/$0.072 and $0.07/$0.281 by provider [S] — [compare](https://openrouter.ai/compare/qwen/qwen4-35b-a3b/tencent/hy4-flash).
- `minimax/minimax-m3.1-flash` (2026-10-19, just before the window): list $0.15/$0.60, cache $0.015, 1M context; aimed at agentic/coding work [S] — [OpenRouter](https://openrouter.ai/minimax/minimax-m3.1-flash).
- `z-ai/glm-5.3-flash` (known): now about $0.042/$0.184 (one page $0.036/$0.082) [S] — [compare](https://openrouter.ai/compare/qwen/qwen3.8-flash/z-ai/glm-5.3-flash). Known problem: reasoning cannot be switched off on GLM-5.3 [M] (human_ab/README2); I did not check whether that holds for Flash today.
- `prime-intellect` Intellect-4 (12-18): $0.10/$0.40, free variant [S] — [article](https://pasqualepillitteri.it/en/news/44126/prime-intellect-intellect-4-mit-weights-free-openrouter). No evidence for Ukrainian or prose.
- Nemotron 3.5 Lightning about $0.04–0.07 / $0.16–0.22 [S, trackers] — [AI IQ](https://www.aiiq.org/models/nvidia-nemotron-3.5-lightning/pricing/). No Ukrainian/prose evidence.
- Outside the limit, so excluded: GLM-5.4 (2026-12-02, $1.20/$4.00) [S] — [OpenRouter](https://openrouter.ai/z-ai/glm-5.4); Gemini 3.8 Flash ($0.75/$3.75) [S] — [compare](https://openrouter.ai/compare/google/gemini-3.8-flash/qwen/qwen3.8-flash).

### Inferences
- `harness/policy.py` takes the worst case of base price and `overrides`; DeepSeek peak $0.30/$1.20 passes. `:nitro` routes can reach $3.04 output, above the limit, and the check works on the model's catalog price, not on the provider that serves: do not add `:nitro` without a provider price cap (guess that OpenRouter's `max_price` would do it; not verified).
- Moving 1017 → 1214 is a one-line change but needs the extractor set re-run first (10 calls).

### Gaps
- Live prices, context, provider list, throughput, structured-output and reasoning flags per provider, caching discounts per provider: **not checked live** (openrouter.ai blocked). Ask the owner to allow openrouter.ai, or run `curl https://openrouter.ai/api/v1/models` on the owner's machine (free).
- I could not get a complete list of models created after 10-22; the list above is what search surfaced and is surely incomplete.
- No deprecation notice found for any model the engine uses; absence in one search is weak evidence.

## Q2. Creative writing, role-play, dark characters, Ukrainian quality

### Takeaway
No public benchmark measures what this engine needs (Ukrainian RP prose from mimo/DeepSeek/Qwen4 class models). The nearest Ukrainian board (UkrQualBench, November 2026) covers few cheap candidates, so our own blind test stays the deciding evidence.

### Cited Findings
- **New: UkrQualBench, November 2026** (Ukrainian naturalness: pairwise ELO, multiple choice, grammar correction; one author's project) [P] — [GitHub](https://github.com/grayodesa/ukrqualbench). ELO: gemini-3.8-flash 1869 (too dear), gpt-6-astra 1707 (too dear), **gemma-4-26b-a4b 1491**, **deepseek-v4-flash 1487** (V4, not V4.1), muse-glimmer-30b 1418, mamaylm-gemma-3-12b v1.0 1404, gemma-4-31b 1371, mamaylm-27b v2.0 1349, mamaylm-12b v2.0 1263, Qwen3-32B 1236, lapa-v0.1.2/0.1.3 1160/1067. MiMo, gpt-6-luna, GLM, Qwen4 are not listed. I did not check how ELO is judged.
- Ukrainian grammar paper (preprint 2611.34016): most models stay under 43%, best GPT-OSS-120B >54%, Lapa 12B 42.1% (5-shot) [S] — [arXiv](https://arxiv.org/pdf/2611.34016).
- EQ-Bench Creative Writing v3 (aggregator copies, unverified): GLM 5.3 2078, DeepSeek V4.1 Flash 1540 (rank 57), V4 Flash 1559 [S] — [benchleader](https://www.benchleader.com/benchmarks/eqbench_creative_writing). Known from our tests: GLM breaks Ukrainian with Latin/Chinese fragments and cannot disable reasoning [M].
- lechmazur story-writing benchmark: Qwen4 Max rank 4, MiMo V2.6 **Pro** rank 24; neither is the cheap variant we would use; English [S] — [GitHub](https://github.com/lechmazur/writing).
- Villains (known, already in 21A): fidelity falls as morality falls, safety-aligned models do worst, general chat strength predicts poorly (preprint 2025-11, ACL Findings 2026 per 21A; abstract and intro read) [P] — [2511.04962](https://arxiv.org/abs/2511.04962).
- MiMo, DeepSeek 1214: **no** role-play, villain or community evidence found [S].
- Qwen4-35B-A3B Ukrainian: the base model sometimes writes half-Latin words and Chinese characters (one community author: 8 broken words in 31 texts; with their LoRA 0, and Ukrainian preferred 43 of 56; judged by LLMs) [P, anecdote with measurements] — [HF LoRA card](https://huggingface.co/strayaway/Qwen4-35B-A3B-Ukrainian-LoRA).
- Our own, unchanged: round 2 of the blind test had mimo flash and pro at 15/15 clean [M]; the owner chose mimo flash for speed (policy.py comment).

### Inferences
- For dark/hostile characters no candidate has evidence either way; it must be tested with our own scenes.
- Unsuitable now: GLM family for narrator/NPC (mixed scripts, mandatory reasoning on 5.3); MamayLM/Lapa (low on UkrQualBench, no gain over Gemma 4); Qwen 27b-class and command-a-plus (reasoning leaks, [M]).
- Qwen4-35B-A3B hosted is cheap enough to test, but expect mixed-script glitches: the engine would need a glitch filter and one retry.

### Gaps
- eqbench.com blocked. No dark-character or Ukrainian data for mimo, Hy4 Flash, MiniMax M3.1 Flash, Ling.
- docs/tools.md still lists gpt-6-luna as narrator/NPC in the "Models" table while policy.py uses mimo: stale doc (not edited; read-only task).

## Q3. Decision / judge / classifier models

### Takeaway
The class grew fast (d1.1, pplx-decider v1.3, Celeris 1.1, Microsoft-Decision-1, Nemotron Decision, open d1-2B). New research says calibration is weaker outside English and depends on wording, so keep questions in English and re-fit thresholds on our own items before switching.

### Cited Findings
Models (all [S] unless marked):
- `liquid/d1.1`: $0.02/M input, output free; d1-ultra is $0.042 — [compare](https://openrouter.ai/compare/liquid/d1-ultra/liquid/d1.1). Liquid's default hosted model [S, aggregator] — [systemonemodels](https://systemonemodels.org/models/).
- `perplexity/pplx-decider-v1.3` and `-flash-v1.3` (2026-11-12): only **:free** listings found; paid v1.2 $0.02 and flash v1.2 $0.01 — [v1.3 free](https://openrouter.ai/perplexity/pplx-decider-v1.3:free), [v1.2](https://openrouter.ai/perplexity/pplx-decider-v1.2).
- `celeris/celeris-1.1-decision`: $0.004/M input, 131k context, listed 2026-12-03 (another page says 11-05), one provider marked "provisional" (needs a privacy setting), vendor claims 80.2% jev-bench and ~40 ms, no independent check, no language claim — [OpenRouter](https://openrouter.ai/celeris/celeris-1.1-decision).
- Jev 1.14 (2026-10-14) is still the current Jev [S, aggregator] — [systemonemodels](https://systemonemodels.org/models/).
- Open weights: LiquidAI d1-2B / d1-Omni-2B GGUF (updated 2026-12-17); the card's language list has no Ukrainian (it has Russian, Polish) [P] — [HF](https://huggingface.co/LiquidAI/d1-2B-GGUF). Community GGUF quants of pplx-decider-flash-v1.3 (4B) exist [P, listing] — [HF](https://huggingface.co/IliaMax/pplx-decider-flash-v1.3-GGUF).
Research (new):
- 2611.33307 (preprint, 2026-11-24, abstract only) [P]: 25 open decision models, 14 languages: all lose accuracy in every non-English language (about 2 to 8 points), confidence falls only half as much (a 95%-accuracy English threshold gave 90% in Tamil); a few thousand target-language examples narrow but do not close the gap; LLM-translated test sets understate it — [paper](https://arxiv.org/abs/2611.33307). Ukrainian per-language result not seen. Matches our EN 97 vs UK 86 for d1-ultra [M].
- TypedBench 2610.11392 (preprint, abstract) [P]: the hosted model tested follows policy but is wording-sensitive and underconfident; with asymmetric costs its probabilities can be worse than its top answer; open decoders apply policies only partly — [paper](https://arxiv.org/abs/2610.11392).
- 2612.07552 (preprint 2026-12-07, abstract) [P]: Jev and other decision models stay confident when the evidence is removed from the input — [paper](https://arxiv.org/abs/2612.07552). Direct risk for perception/knowledge judgments.

### Inferences
- Engine step: `harness/policy.py` `DECISION_MODELS` allowlist and `DEFAULT_JUDGE_FIRST`. Candidates d1.1 and v1.3 need allowlist entries; price saving is negligible (cost was $0.001/hour [M]), so switch only for accuracy or calibration.
- A free-only v1.3 must not be the only route (rate limits).
- Add 5–10 "evidence removed" items to the judgment set: a judge that stays confident there is unsafe for the knowledge-leak checks.
- The owner's distrust of OpenAI: luna is still the escalation judge; our earlier numbers put DeepSeek as LLM judge at 89.6% vs luna 95.8% [M], so test DeepSeek 1214 before replacing.

### Gaps
- Prices for Microsoft-Decision-1 and Nemotron 3.5 Decision 8B not found. No independent calibration numbers for d1.1, v1.3, Celeris. No Ukrainian numbers for any of them.

## Q4. Local on 8 GB VRAM (shared with desktop), inference servers, fine-tuning

### Takeaway
The one serious new local candidate is Qwen4-35B-A3B (MoE with disk-backed n-gram table, community reports 22–64 tok/s on 8 GB against our 27 tok/s for Gemma 4 26B), but RAM pressure and Ukrainian glitches make it a test, not a switch. A custom LoRA does not pay off now.

### Cited Findings
- Now: Gemma 4 26B-A4B QAT, ~27 tok/s generation, 190–300 prompt, ~6.6 GB VRAM; live turn: first word far worse than hosted (55–212 s), 0.2 GB RAM free and 12 GB swap [M] (docs/local-llm.md, reports/local/SUMMARY.md).
- Qwen4-35B-A3B on 8 GB, community [S, anecdotes, different quants/RAM]: ~64 tok/s (RTX 3070, 64 GB RAM, 64k ctx) — [guide](https://lowvramlab.com/notes/qwen4-35b-a3b-8gb-vram-guide); ~53 (Unsloth, 4-bit); 22–31 in typical 32 GB setups — [dev.to](https://dev.to/8gblab/qwen4-35b-a3b-hits-4195-toks-on-8gb-vram-stratas-unmerged-pr-beat-llamacpp-by-379-138a). Attribution of individual figures to these two pages is uncertain (search summary).
- Unsloth docs [S]: UD-Q4_K_XL about 21.6 GB file (for 32 GB systems); separate n-gram "engram" file 11.5 GB (IQ4) to 41 GB (BF16), kept on SSD when RAM is short; 3-bit runs on 18 GB RAM; MTP speculative decoding (`--spec-type draft-mtp`); needs llama.cpp master with PR #33626 — [Unsloth](https://unsloth.ai/docs/models/qwen4). The Ukrainian LoRA card reports ~25 tok/s even on an iGPU [P] — [HF](https://huggingface.co/strayaway/Qwen4-35B-A3B-Ukrainian-LoRA).
- llama.cpp `--moe-cache-mib` (VRAM cache for experts held in RAM, up to ~2.2x decode claimed) is reported by secondary sites; I could not confirm it in an official source [S] — [runaihome](https://runaihome.com/blog/llama-cpp-v0-7-0-moe-cache-gpu-guide-2026/).
- Gemma 4 12B QAT GGUF (official, about 6.6 GB VRAM in one report) fits with little offload [S/P] — [HF](https://huggingface.co/google/gemma-4-12B-it-qat-q4_0-gguf). Its Ukrainian is not on UkrQualBench. No Gemma 5 found [S].
- Uncensored builds exist for Qwen4-35B-A3B and Muse Glimmer 1.5 (30B dense; a poor fit for 8 GB, inference) [P, listing] — [HF](https://huggingface.co/AtomicChat/Qwen4-35B-A3B-Uncensored-GGUF).
- Fine-tuning prices [S, third-party blogs, conflicting]: Together LoRA about $0.34–0.48 per M training tokens up to 16B (min $4), ~$1.50 for 17–69B; Fireworks ~$0.50 / ~$3.00 and serves the tune at base price — [guide](https://guptadeepak.com/tools/top-8-fine-tuning-model-customization-platforms-2026/). Unsloth: Qwen4 UD-Q4_K_XL attention-LoRA on 8 GB VRAM + 32 GB RAM [S] — [train guide](https://unsloth.ai/docs/models/qwen4/train).
- LoRA vs prompting for role-play fidelity: **no direct comparison found**; related preprints only (prompt compliance decays with conversation length — [2609.24532](https://arxiv.org/pdf/2609.24532)) [S].

### Inferences
- Local is for offline/private play, not for speed or quality: hosted costs about cents per hour [M].
- Test order: (1) Qwen4 UD-IQ4_XS or IQ3 + Ukrainian LoRA, same 4-turn `experiments/local_live_check.py`; (2) Gemma 4 12B QAT as the "fits on the card, leaves RAM free" option. Cost $0, 30 GB+ download, a llama.cpp update.
- The turn makes 12–58 calls [M], so prompt-processing speed and cache reuse matter more than tok/s; Qwen4's hybrid attention may limit partial prefix reuse in llama.cpp (guess, not checked).
- LoRA: OpenRouter is the engine's hosted path and I saw no way to serve our own adapter there (guess, not checked), so a LoRA means local play or a new host. Training on book text would also send `data/` content to a third party: do not. Try ready-made adapters first.

### Gaps
- No measurement on an RTX 3070 **laptop** with a desktop running; the owner's RAM size is not in the files I read. No Ukrainian evaluation of local judges.

## Q5. Cheap bake-off plan on the engine's own sets

### Takeaway
Everything needed exists (`experiments/bakeoff/testset`: 9 narrator, 12 NPC, 10 extract, 60 judgments; 68 graded NPC-check lines; 7 human A/B moments). Each step below should cost well under $0.20.

### Cited Findings
- Measured costs to scale from: text call $0.00005–0.0001; decider $0.003–0.004 per 1000; human A/B round about $0.004–0.016 per model for 15 samples; all of task 7 ≤ $0.13 [M] (reports/bakeoff/SUMMARY.md, human_ab).
- Runners: `experiments/bakeoff/run_text.py` (`--models`, `--sets`), `run_decide.py`, `experiments/human_ab/run2.py` [P].

### Inferences
(estimates, not measured)
| # | Test | Candidates | Calls | Est. USD |
|---|---|---|---|---|
| A | Extractor set, 3 repeats | DS 1017 (baseline), DS 1214, Qwen4-35B, mimo flash | 120 | < 0.05 |
| B | Narrator + NPC sets, 2 repeats, automatic glitch filter first | mimo (baseline), DS 1214, Qwen4-35B, Hy4 Flash | 168 | < 0.03 |
| C | New "dark characters" set: 8 scenes (liar, extortioner, hostile guard, open threat...) x 2; blind, owner grades | same 4 | 64 | < 0.02 |
| D | Survivors of B and C on the 7 human A/B moments | 2 + baseline | ~45 | < 0.05 |
| E | Judgments: 60 items + Ukrainian variants + 10 "evidence removed" items; NPC-check 68 lines; re-fit 0.7 and 0.8 thresholds | d1-ultra, d1.1, pplx v1.3 free, Celeris 1.1 | ~700 decisions | < 0.01 |
| F | Latency: 20 real engine prompts incl. 3 of ~100k characters, streamed, record first token, provider, cached tokens, run twice | top 3 | ~120 | < 0.15 |
| G | Local (free): local_live_check + sets A, B | Qwen4+LoRA, Gemma 4 26B, Gemma 4 12B | - | 0 |
- Order: A and E first (objective, automatic), then B-C-D (needs the owner for 20–30 minutes; that time is the owner's).
- Run at temperature 0.8 (as the engine does for mimo), reasoning off; count "reasoning refused" (400 retry in providers.py) as a fail for the fast lane.
- Code work needed: allowlist entries in policy.py for new deciders; new test items for C and E.

### Gaps
- 9–12 items per set is small; differences under ~0.3 points are noise (stated in the bake-off report).

## Q6. Dated shortlist per role (2026-12-24)

### Takeaway
Change nothing blindly: the defaults remain reasonable; test DeepSeek 1214 and Qwen4-35B-A3B, and d1.1 for judging.

### Cited Findings
Prices per M in/out, [S] unless marked; sources are in Q1–Q4 ([MiMo](https://openrouter.ai/xiaomi/mimo-v2.6-flash), [Qwen](https://openrouter.ai/qwen), [DeepSeek 1214](https://openrouter.ai/deepseek/deepseek-v4.1-flash-1214:nitro), [d1.1](https://openrouter.ai/compare/liquid/d1-ultra/liquid/d1.1), [Ling](https://openrouter.ai/inclusionai/ling-3.1-flash)).

| Role | Keep now | Test | For / against | Do not use |
|---|---|---|---|---|
| Narrator | mimo-v2.6-flash ~0.14/0.28 | DS V4.1 Flash 1214; Qwen4-35B 0.02–0.06/0.15–0.36 | mimo: clean in our test, slow first word on some providers. DS: the 1017 build had 0 glitches of 6 in our round 1 [M]; peak price 0.30/1.20. Qwen4: very cheap, mixed-script risk | GLM 5.x, command-a-plus, MamayLM/Lapa |
| NPC lines | mimo-v2.6-flash | same + Hy4 Flash ~0.02–0.07/0.07–0.28 (no UK evidence) | villain ability unknown for all; test C | Qwen 27b-class (reasoning leaks) |
| Extractor / JSON | DS 1017 0.15/0.60 (official) | DS 1214; mimo; Qwen4-35B | 1017 measured 95% recall [M]; newer build exists | MOPD variant (no response_format) |
| Judge, first | d1-ultra 0.042/0 | d1.1 0.02/0; pplx v1.3 (free only); Celeris 1.1 0.004/0 | price irrelevant; choose by accuracy on UK items | Laya zero-shot [M]; glimpse (over price limit, [M]) |
| Judge, escalation | gpt-6-luna 0.10/0.50 | DS 1214 as LLM judge | luna best measured; owner distrusts OpenAI | — |
| Reader / translator / assistant | ling-3.1-flash 0.075/0.225 (discounted) | Ling 3.2 Flash (price unknown), mimo | no new Ukrainian translation evidence | — |
| Local 8 GB | Gemma 4 26B-A4B | Qwen4-35B-A3B + UK LoRA; Gemma 4 12B QAT | see Q4 | Muse Glimmer 30B dense, MamayLM/Lapa |
| Embeddings | qwen3-embedding-8b 0.01 (32k–41k ctx) | EmbeddingGemma 2 local (270M text part, 768d, 100+ languages, Apache) | hosted one is calibrated (SEM_MIN 0.56); a switch means re-calibrating and re-embedding | — |
| Reranker | none | only if retrieval misses are seen: voyage rerank-3-lite (~$0.10 per 1000 queries), Cohere Rerank 5 Fast ($0.02/M), qwen3-reranker-8b (~$1.49 per 1000) | English-centred vendor benchmark; extra call adds latency; the engine already verifies relevance with the judge | add now (owner wants simplicity) |

- Embeddings/rerank sources: [OpenRouter embeddings blog](https://openrouter.ai/blog/insights/best-embedding-models-2026/), [rerank blog](https://openrouter.ai/blog/tutorials/reranking-rag/), [rerank API](https://openrouter.ai/docs/guides/overview/multimodal/rerank) [S]; [EmbeddingGemma 2 card](https://huggingface.co/google/embeddinggemma-2) [P].

### Inferences
- The known pain "first word 7–30 s" is likelier a provider/pipeline problem than a model one: for mimo, providers differ several-fold on AA. Cheapest experiment: test F with provider pinning/sorting (`provider` routing field) before changing models. Gain unknown; cost under $0.15; risk: a pinned provider goes down (keep the 20 s fallback).

### Gaps
- Speed (first token, tok/s) for every candidate except MiMo: not found.

## Ranked top 5 and limits

### Takeaway
1. Measure first word per provider for mimo (and DS) with our own prompts, including long ones; log cached tokens (test F).
2. Re-run the extractor set with DeepSeek 1214 against 1017; switch if not worse (test A).
3. Add a small "dark characters" set and test mimo, DS 1214, Qwen4-35B blind (tests B–D).
4. Re-run judgments with d1.1 and v1.3 plus "evidence removed" and Ukrainian items; keep English questions (test E).
5. Local, free: Qwen4-35B-A3B with the Ukrainian LoRA vs Gemma 4 26B (test G).

Do not: switch any default on leaderboard or search numbers; train our own LoRA; add a reranker now; adopt a `:free`-only or "provisional" provider as the sole route.

### Cited Findings
- See Q1–Q6.

### Inferences
- Confirmed new since 10-22: DS 1214, Qwen4-35B-A3B, Hy4 Flash, GLM-5.4 (over limit), pplx-decider v1.3, d1.1 listing, Celeris 1.1, the three decision-model preprints, UkrQualBench November board (new to this project).
- Already known: villain paper, GLM Ukrainian glitches, EN>UK judging gap, Gemma local speed.

### Gaps
- Could not check: any live OpenRouter page or catalog, Artificial Analysis, EQ-Bench; speed of candidates; role-play community reports; a full list of models released after 10-22; any claim by running a model (no paid calls).
