# Memory, state tracking, knowledge isolation and belief

Researched 2026-12-24. Web and code reading only, no paid API calls.

Tags: **NEW** = not in our earlier reports. **KNOWN** = already in `reports/research/*`. Read depth: **[HF]** = opening part of the paper (abstract, intro) read through the Hugging Face mirror; **[abstract]** = abstract or AI summary page only; **[snippet]** = search-tool summary only, numbers not checked against the paper. All arXiv items are preprints unless a venue is named. `arxiv.org` and `aclanthology.org` are not reachable from this session (they would have to be allowed in the network settings), so no PDF was read.

## Key question 1. Agent memory, provenance, temporal memory, forgetting, retrieval: what is new, and simple vs complex

### Takeaway
Measurements keep favouring our shape: raw append-only records plus better selection at read time beat write-time rewriting. The two places where simple approaches do fail are changed facts (supersession) and writes that compose facts the history never said, and our engine currently handles the first one nowhere that I found.

### Cited Findings
- **Raw beats rewritten (NEW).** 3x3 study on LoCoMo: retrieval method moves accuracy by 20 points (57.1% to 77.2%), write strategy (raw chunks, fact extraction, summaries) by only 3 to 8; raw chunks need zero LLM calls and match or beat the others. 2026-03, preprint, authors' own measurement, chat QA, GPT-5-mini. [HF] — [arXiv 2603.02473](https://arxiv.org/abs/2603.02473)
- **Continuous consolidation degrades memory (NEW).** LLM-rewritten memories first help, then degrade, and can fall below no memory; keeping raw episodes stays competitive; agents allowed to choose mostly keep raw episodes. 2026-05, preprint, ARC-AGI-style agent tasks, not dialogue. [HF abstract] — [arXiv 2605.12978](https://arxiv.org/abs/2605.12978)
- **Written memories are often unsupported (NEW, since our reports).** Audit of two memory corpora: 17 to 21% of memories stay unsupported even after searching the wider history; LLM verifiers still admit unsupported memories 59 to 89% of the time; valid facts combined into a claim the history never made are the hard case. 2026-09-28, preprint. [HF] — [arXiv 2609.36130](https://arxiv.org/abs/2609.36130)
- **Read-time judging with a decision model (NEW).** "Mnemon" keeps raw dated records, an LLM plans searches, the Jev decision model (the same family as our judge) does yes/no "is this record needed / no longer current", rules with a budget build a view under 4k tokens per question. Reports 91.7% LoCoMo, 83.8% LongMemEval-S; cost per question grows 1.11x from 100K to 10M tokens of history; Jev separated gold evidence better than two LLMs (AUC 0.942 vs 0.900 and 0.853) and 3 to 11x faster. 2026-09-30, preprint, authors' own numbers, personal-assistant QA. [HF] — [arXiv 2609.36059](https://arxiv.org/abs/2609.36059)
- **Superseded facts are the weak spot (NEW).** With full context an agent answers 92% on LongMemEval knowledge-update questions; with a bounded self-maintained memory 77%, even on a frontier model; bigger memory and bigger model do not close it. 2026-06, preprint. [HF] — [arXiv 2606.27472](https://arxiv.org/abs/2606.27472)
- **Similarity cannot tell old from new (NEW).** Embedding similarity separates a contradicted fact from a duplicate at AUROC 0.59; plain RAG served the superseded value 15 to 40% of the time; a deterministic (subject, relation, object) supersession ledger with no LLM on the read path took it to about 0. 2026-06, draft preprint, code and config domains, not fiction. [HF] — [arXiv 2606.26511](https://arxiv.org/abs/2606.26511)
- **Invalidation can misfire (NEW).** Open Graphiti issue (2026-08-04): "Edge invalidation searches the whole graph, so unrelated facts retire each other"; another open one (2026-07-30): episodes silently dropped. Anecdote; only titles and metadata read. — [graphiti #1728](https://github.com/getzep/graphiti/issues/1728), [graphiti #1707](https://github.com/getzep/graphiti/issues/1707)
- **Write-time extraction produces junk (NEW).** Mem0 user audit titled "after auditing 10,134 mem0 entries: 97.8% were junk" (2026-03, closed) and an open issue on append-only extraction surfacing stale or contradictory facts (2026-04). One user's setup; titles only. — [mem0 #4573](https://github.com/mem0ai/mem0/issues/4573), [mem0 #4956](https://github.com/mem0ai/mem0/issues/4956)
- **A file-based agent harness generalises best (NEW).** Eight memory systems on five task families: flat text files that the agent manages with tools ranked best across tasks. 2026-06, preprint; agent tasks, several tool calls per step (too slow for us). [HF] — [arXiv 2606.04315](https://arxiv.org/abs/2606.04315)
- **Multi-party chat favours BM25 (NEW).** Best memory system 46.0% average; plain BM25 matches or beats most, because compression drops who-said-what structure. 2026-05, preprint. [snippet] — [GroupMemBench](https://arxiv.org/html/2605.14498v1)
- **Role-play memory should store what an event means to the character (NEW).** "RoleMemo": a trained 4B persona-conditioned memory writer beats much larger models used as writers. December 2026, preprint. [snippet] — [arXiv 2612.06745](https://arxiv.org/abs/2612.06745)
- **KNOWN, still standing:** structured fact stores 0.70 to 1.00 vs embedding retrieval 0.30 to 0.95 ([2609.05441](https://arxiv.org/abs/2609.05441)); over nine weeks a curated-summary memory fell 96% to 72% while a provenance-typed graph rose to 90% ([2607.21962](https://arxiv.org/abs/2607.21962)).

### Inferences
- Do NOT adopt Mem0, Graphiti/Zep or another memory product: our log plus `facts`/`fact_knowers` already has the provenance, two times and rollback these systems approximate, and their weak points (junk, wrong invalidation, extra LLM calls per write) would add latency and risk. 
- Do NOT add periodic LLM "rewrite the character's memory". If a summary is needed, make it a derived record with links to its sources, never a replacement (the existing `PERIOD_SUMMARY` in `harness/world/world.py` is code-built, which is the safe form).
- **Code observation, not a paper:** `harness/facts.py::visible_to` filters only rolled-back records; I found no "superseded" or "stale" handling in `facts.py`, `db.py`, `context.py` or `pipeline.py`. So "the gate is closed" and "the gate is open" would both sit in a prompt, ordered only by time and without dates.
- **Proposal (supersession per knower):** on the slow lane, for each new fact, take a few FTS candidates about the same people or place, ask Jev "does the new record replace the old one?", store the answer as a derived event (rolls back with its cause). At render time hide or mark the old fact only for holders who also know the new one. A character who never heard the news keeps believing the old version, which gives false beliefs at no extra cost and fits decisions.md (news may never arrive). Work: small to medium; cost: one batched judgment per new fact; latency: none on the fast lane; risk: wrong supersession (restrict candidates, mark "earlier: ..." instead of deleting). Test offline: 30 hand-written Ukrainian pairs (replaces / coexists / contradicting rumour that must coexist).

### Gaps
- No memory measurement on Ukrainian, on invented fiction, or on role-play quality over hundreds of turns was found. All numbers above are question-answering on chat or agent logs.
- I did not find November 2026 work that changes these conclusions; the search tool surfaced little with 2611 ids, which is not proof that none exists.
- Forgetting/decay: only survey-level and method papers ([2606.12945](https://arxiv.org/html/2606.12945), [snippet]); no measurement showing players prefer characters that forget.

## Key question 2. Stopping knowledge leaks, and how leaks are measured

### Takeaway
The strongest new result supports our design: removing what the character did not perceive from the context works everywhere, while instructing the model to ignore it does not. The remaining holes are (a) pretrained book knowledge, where models know the boundary and answer anyway, and (b) anything our perception step counts as "heard" that the character could not actually understand.

### Cited Findings
- **Curse of knowledge in role-play (NEW).** 480 scenes, each with a counterfactual twin that changes only the hidden fact (so lucky guesses are measured). 11 open-weight models: for speech a character cannot understand or hear, the fact is used 67 and 72 points above that baseline, although most models correctly say what the character perceives. Also leaks for hidden actions and private messages; writing as the scene's author leaks nearly as much; thinking rarely helps; changing only layout or character description moved two compliant models from under 10 to over 60 points; 5 of 6 proprietary models rarely leak, depending on input format. The only fix that works everywhere is giving the model only what the character observes. Xiao Zhang, University of Groningen, October 2026, preprint. [snippet] — [arXiv 2610.17327](https://arxiv.org/abs/2610.17327), code and scenes: [GitHub](https://github.com/1npc/curse-of-knowledge-roleplay)
- **Pretrained knowledge is a compliance failure (KNOWN paper, more detail now).** CHARM: 40 characters; models often say a question is outside the character's knowledge and then answer it anyway; re-asking shows many are "verified parametric overrides" (the model stores the fact and fails to suppress it). Measured with multiple-choice questions that allow abstaining, in two stages (awareness, compliance). 2026-09-01, preprint. [HF abstract] — [arXiv 2609.01352](https://arxiv.org/abs/2609.01352)
- **Detecting character knowledge errors is hard (KNOWN).** RoleKE-Bench: models struggle to detect both known and unknown knowledge errors, especially for familiar knowledge; a "recall, then doubt" two-step helps. 2024, preprint. [HF] — [arXiv 2409.11726](https://arxiv.org/abs/2409.11726)
- **Perspective-bounded memory (KNOWN).** ReverieMem: +34.6 points knowledge-boundary fidelity on KBF-QA (4,386 questions, 8 novels). 2026-06. [snippet] — [arXiv 2606.25632](https://arxiv.org/abs/2606.25632)
- **Admissibility is separate from relevance (NEW).** A retrieved record can be relevant but not allowed (other owner, superseded, forgotten); filtering by owner before ranking raised top-20 recall of the needed record from 0.432 to 0.533; text-only verifiers failed to detect violations at a 1% false-denial limit. October 2026, preprint. [HF] — [arXiv 2610.07309](https://arxiv.org/abs/2610.07309)
- **Extraction attack on memory (NEW, not read).** A paper "Every Secret Leaves a Trail in the Long-Term Memory of LLM Agents" exists (2610.21405); a security concern for shared services, not for a single player. [snippet] — [arXiv 2610.21405](https://arxiv.org/pdf/2610.21405)
- **Unlearning needs weights (NEW).** Role unlearning work (RoleMoE, 2026-11-14) modifies a mixture-of-experts model; generation-time restriction methods also sit inside inference. [abstract] — [arXiv 2611.19393](https://arxiv.org/abs/2611.19393), [GUARD](https://arxiv.org/abs/2505.13312). Surveyed attack work shows erased knowledge can be recovered: [arXiv 2506.17279](https://arxiv.org/abs/2506.17279).

### Inferences
- Unlearning book knowledge is not an option: hosted `mimo-v2.6-flash`, no weights access, 8 GB local GPU. Only two levers remain: context construction and output checking. Do NOT add more "you don't know X" rules to NPC prompts; naming the forbidden fact puts it in the context, which is the failure measured above.
- **Comprehension, not just audibility.** I grepped `harness/*.py` for understanding, Elder Speech and whisper handling and found none (perception is by presence). If so, a peasant who hears a line in Elder Speech, or a remark muttered to one person, gets its full text in his prompt, which is exactly the worst leak case in 2610.17327. Fix: a perception level per witness (full / heard sounds only / nothing), rendering "they said something in Elder Speech" instead of the text. Touches `harness/perception.py`, `context.py::_line`/`_seen`, the extractor's knower list. Work: small; cost: at most one batched yes/no per foreign or quiet line; risk: over-hiding. Guess: rare in play today, very visible when it happens.
- **Cheap leak benchmark from the paper's design:** 20 to 30 Ukrainian scene pairs that differ only in the hidden fact, run through our real `character_view` and `_npc_line` on the live cheap model; count how often the line mentions its own twin's secret minus the other twin's. It separates retrieval leaks (fact present in the prompt: a bug) from pretraining leaks (fact absent: canon pairs, e.g. asking about a later book event). The authors' scorer and scenes are public and could be adapted. A live run costs cents; building it is about a day of work (guess).
- Our output check is one yes/no on the whole line (`pipeline.py::_suspicion`, `UNKNOWN_CLAIM_Q`). The 21B probe already found claim splitting catches 24 of 25 leaks but over-flags (`reports/research/21B_tone_leaks.md`); nothing new I found replaces that plan.

### Gaps
- No method was found that reliably suppresses memorised book knowledge through a hosted API.
- Nobody measures leaks in Ukrainian or for Sapkowski; rates for `mimo-v2.6-flash` are unknown.
- The full 2610.17327 paper (exact mitigations, model names) could not be opened.

## Key question 3. Selecting a small context for an NPC from a very long history

### Takeaway
Our NPC prompt has a budget for dialogue (last 10 lines) and portrait (260 words) but none for knowledge or attitudes, so it grows linearly with play. The evidence says fix this by selecting raw records at read time, not by summarising them away.

### Cited Findings
- **Code (this repo).** `ContextBuilder.character_view` (`harness/context.py`) appends every fact from `visible_to` and every attitude, unbounded; `history_limit` is 10 for dialogue; the narrator appends every campaign fact the player character can know. Soak runs hit 104,470 characters for an NPC prompt and 77,814 for the narrator, with deliberately long texts; real play not measured (`reports/hardening/soak.md`).
- Retrieval quality matters more than write sophistication (20 vs 3 to 8 points) — [arXiv 2603.02473](https://arxiv.org/abs/2603.02473) [HF].
- A judged view under 4k tokens per question held up on histories up to 10M tokens — [arXiv 2609.36059](https://arxiv.org/abs/2609.36059) [HF].
- A recency-only window scored below structured memory at the same token budget — [arXiv 2607.21962](https://arxiv.org/html/2607.21962v1) [snippet] (KNOWN paper).
- What summaries lose: exact wording, names, qualifiers; compression can also add relations or change event status — [arXiv 2603.02473](https://arxiv.org/abs/2603.02473), [arXiv 2609.36130](https://arxiv.org/abs/2609.36130); a vendor blog reports raw messages beating summaries on three datasets ([Couchbase](https://www.couchbase.com/blog/what-we-learned-evaluating-agent-memorythe-results-part-2/), [snippet], weak).
- Character "arc up to now" beat retrieval of similar scenes for in-character behaviour, most where retrieval finds nothing (KNOWN, EMNLP 2026) — [arXiv 2606.05553](https://arxiv.org/abs/2606.05553).
- **Literary role-play ordered by story time and actions (NEW).** ACTOR builds behaviour trajectories from novels and trains a model on next behaviour; needs training, not adoptable. November 2026. [snippet] — [arXiv 2611.03184](https://arxiv.org/abs/2611.03184)

### Inferences
- **Proposal: a knowledge budget in code, no new model.** Keep (1) facts about people present, the place, the speaker; (2) high-notability and unresolved items (debts, promises, deaths, injuries done to them); (3) the newest N; (4) top-k by the existing Ukrainian full-text ranking against the current line, over the rest. Show a relative time on each line ("yesterday", "a month ago"; `knowledge.py` already has the wording). Touches `context.py::knowledge_lines`/`character_view` and the narrator's campaign block. Work: small to medium; money: saves; latency: saves (guess: real share of the 7-30 s first word is unmeasured).
- **The leak and "how does he know" checks must still see everything.** `known` (used by the check) is built from the same list. If the generator gets a subset and the checker gets the same subset, a legitimately known fact outside it is flagged. Build the checker's context by searching the holder's full record with the candidate line as the query.
- **Cache order.** The builder deliberately puts slowly growing knowledge first for prompt caching. Keep a stable block (core, permanent ties) first and put the query-dependent selection after it, otherwise the cache hit is lost.
- **What is lost:** a character may fail to raise an old matter nobody mentioned ("you owe me since spring"). Rule (2) above and the existing `noticed`/`intents` sections are the guard. Do NOT use embeddings or an LLM reranker on the fast lane before measuring that lexical plus entity selection misses things.
- **Test offline at zero cost:** replay soak logs, print prompt characters per section per turn; plant 20 old facts that a later question needs and check they survive selection.

### Gaps
- No study gives a good token budget or salience formula for NPCs; any N and k are our own tuning.
- How prompt size affects first-word latency on our provider was not measured.

## Key question 4. Rumours, false beliefs, trust in sources; does it matter to players

### Takeaway
There is solid evidence that LLM agents swallow and pass on false claims, and essentially none that players notice or value a belief model. Do the cheap rendering of source and doubt, and do not build a rumour-mutation system yet.

### Cited Findings
- **Agents accept and spread fabrications (NEW).** Multi-agent study: dissemination reach up to 96%, acceptance barely declines after the fabricator leaves, targeted correction beats prevention. 2026-10, preprint. [snippet] — [arXiv 2610.33026 listing](https://arxivsignals.io/papers/2610.33026)
- **Selected true facts can steer to false beliefs (NEW).** Success 74.4% on proprietary and 70.6% on open-weight models across 14 families. ACL 2026 main (per search result), and arXiv. [abstract] — [arXiv 2601.01685](https://arxiv.org/abs/2601.01685)
- **Stated trust and behaviour diverge (NEW to us).** Role-playing agents act inconsistently with the trust they state. 2025-07, preprint. [abstract] — [arXiv 2507.02197](https://arxiv.org/abs/2507.02197)
- **Prior art for character belief with evidence, mutation and lies** is the hand-built Talk of the Town system, where mutation likelihood depends on the kind of fact. 2017, book chapter and paper, no LLM. [snippet] — [Game AI Pro 3, ch. 37](https://www.gameaipro.com/GameAIPro3/GameAIPro3_Chapter37_Simulating_Character_Knowledge_Phenomena_in_Talk_of_the_Town.pdf)
- **Player evidence is missing.** A mapping study of 42 papers on LLM NPCs reports no shared believability benchmark, long-term memory in only 31% of systems, and NPC-to-NPC gossip as unexplored in narrative RPGs. November 2026. [snippet] — [arXiv 2611.05427](https://arxiv.org/pdf/2611.05427)
- A randomised study (N=130) of LLM vs scripted NPCs reportedly found higher cognitive load and no significant gain in overall experience; source is a research index, original not read, not about memory. [snippet, weak] — [index](https://arcanumrpgs.com/research/)
- **Code (this repo).** `harness/belief.py` returns a neutral 0.5 by design; knowledge lines show "(heard from X)" but no degree of belief (`context.py::_known`).

### Inferences
- Player claims must never become belief automatically: they are stored as "X said Y" already; the findings above say a model reading that line will tend to treat it as true. Cheapest step: render second-hand lines as "X claims: ..." and, using the existing relation trust with X, add one of three words ("you believe it", "you doubt it", "you do not believe it"). Code only, no new calls. Test: pairs of scenes with trusted vs distrusted source, count whether the NPC acts on the claim (cost: cents). Note 2507.02197: check behaviour, not what the NPC says it believes.
- Do NOT build probabilistic belief propagation or a mutation graph now: no player-facing evidence, and the owner wants simplicity. Per-knower supersession (KQ1) plus separate rumour versions as separate facts already gives divergent beliefs.
- Whether it matters to players can only be answered by our one player: after real play, note whether "he believes an outdated rumour" moments were noticed as good or as errors. Guess: they read as bugs unless the line shows the source ("Borys told me...").

### Gaps
- No study of players' reaction to NPC false beliefs, rumour distortion or forgetting was found.
- Venue proceedings (AIIDE, CoG, FDG 2026) were not searched directly.

### Ranked top 5 for this topic
1. **Knowledge budget for NPC and narrator prompts**, with the checker searching the full record (KQ3). Touches `context.py`. Gain: bounded prompt, cost and latency; risk: an old matter not raised.
2. **Twin-scene leak benchmark in Ukrainian** on the live model (KQ2). It is the missing measure for every other change here. Cost: about a day plus cents (guess).
3. **Per-knower supersession of facts** by a Jev yes/no on the slow lane (KQ1). Fixes contradictory old/new lines and yields outdated beliefs for free.
4. **Comprehension level in perception** (foreign language, whisper) (KQ2). Small change, closes the worst measured leak type, if my grep finding holds.
5. **"X claims" plus a trust word on second-hand knowledge** (KQ4). Nearly free.

**Do not:** adopt a memory framework or graph database; add LLM consolidation that overwrites; attempt unlearning; add "you must not know" prompt rules; build rumour physics.

### What I could not check
- No PDF was opened; `arxiv.org` and `aclanthology.org` are blocked in this session. Items marked [snippet] rest on a search tool's summary and should be re-read before any of their numbers is quoted as fact.
- GitHub issue bodies were not readable (repositories not attached to the session); only titles, dates and states.
- Code claims come from reading and grep, not from running the engine; "not found" for supersession and comprehension handling needs a confirming test.
