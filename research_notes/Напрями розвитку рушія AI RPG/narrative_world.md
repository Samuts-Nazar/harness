# Narrative direction, world simulation, NPC initiative, outcome judging (2026-12-24)

Reading key: [src] = I opened the source text (usually only part of it); [snip] = search-result summary only, numbers unverified; [code] = read in this repo. "New" = dated Oct 2026 or later; "older" = before October. arxiv.org and pith.science did not resolve in this session (network allowlist), so papers were read through Hugging Face paper pages where mirrored.

Already in earlier reports (18B) and not repeated here: commit outcomes before prose (done), drama manager not recommended, story sifting (Ryan, Winnow, Lessard 2026), Versu social practices, Drama Llama, canon calendar, NPC initiative scheduler, anti-positivity, Agentopia/Emergence World.

## 1. Multi-party dialogue: who speaks, initiative, silence, unaddressed questions, own goals

### Takeaway
The one measured method that fits is "motivation to speak": each character holds a short private thought or want and code/judge decides whether it is strong enough to take the floor; pure next-speaker prediction was rated worse. The engine's two concrete gaps are visible in code: the director prompt has no branch for a question thrown to the room, and off-screen goals never produce anything.

### Cited Findings
- Inner Thoughts (CHI 2025, peer reviewed, older, not in earlier reports) [src]: agent generates covert thoughts, rates motivation 1-5 (arguing for and against speaking, which the authors say reduces overrating), adds a bonus for long silence, speaks on open turns only above a threshold, interrupts above a higher one. Against next-speaker prediction + persona: 100 simulated 4-AI chats, 10 human raters, significantly better on all 7 scales (strongest: turn appropriateness, coherence), preferred 82% of the time. Casual chat, GPT-3.5-era baseline, no role-play game. — [arXiv 2501.00383](https://arxiv.org/html/2501.00383)
- Speak-or-stay-silent benchmark (Mar 2026, preprint, older) [src]: 120K+ decision points, 8 LLMs fail zero-shot; supervised fine-tuning gains up to 23 points balanced accuracy. Its cases separate "directly addressed", "expected to respond without being named", "bystander", "talked about but not addressed". Meeting/TV corpora, not fiction. — [arXiv 2603.11409](https://arxiv.org/html/2603.11409)
- RealTimeTurn (Dec 2026, preprint, new) [src abstract]: a policy that won on offline metrics showed no reliable difference in blind human judgement of appropriateness (-0.29, 95% CI -0.80..0.21). Voice domain. — [arXiv 2612.23750](https://arxiv.org/html/2612.23750)
- [code] `harness/director.py::next_floor_questions`: the `next` question tells the judge what to do if the last line addressed the player or another character, else "Choose nobody when the exchange has run its course". Nothing covers a question to no one in particular. `addressee_question` explicitly answers "nobody" for a remark to no one. `reports/hardening/SUMMARY.md` lists "nobody answers an unaddressed question" as open. — [repo]
- [code] `harness/pipeline.py`: `MAX_EXCHANGE_LINES = 6`, one NPC never takes two steps in a row; silence and gesture are explicit shapes. — [repo]
- [code] `harness/world/world.py::_agent_job/_agent_apply`: options are routine / own goal / report / tell / hide / seek player. `seek player` is offered only when there is pending news; `own goal` logs only "worked on their own business" and creates no fact and no intent. Goals are one static sentence. — [repo]

### Inferences
- Unaddressed question (guess, very cheap): add one sentence to the `next` prompt ("a question or remark thrown to the room is usually answered by whoever has a reason or knows"), or a yes/no "was that a question to the room?" that removes `nobody` from the options on step 0. Test: 20 frozen scene states with a question to the room plus 20 where silence is right; decider only; cost cents, no added latency. Risk: every remark gets answered; the negative set measures that.
- Initiative in scene (guess): add a one-line "what X wants right now" to the director state per present NPC (from portrait, goal, unsaid remainder, intents) rather than a new thought-generation call. This is Inner Thoughts reduced to the engine's typed judge; the paper did not test this reduced form. Gain: NPCs that bring their own topic. Cost: zero calls, a few hundred tokens. Test: replay frozen states with/without, count NPC-initiated topics and blind-rate.
- Goals off-screen (guess): when `own goal` wins, make one cheap call "what did X get done or what went wrong" and store it as a fact plus, if it concerns the player, an intent. This reuses the existing tell-later path; at most one call per met NPC per 8 game hours. Risk: invented facts contradicting canon; restrict to the person's own affairs.
- Do not fine-tune a turn-taking model (GPU and data limits; fiction differs from meetings). Do not add a full thought reservoir per NPC: it multiplies calls against a 7-30 s first word.

### Gaps
- No measured study found on NPC initiative in a single-player RPG. A 2026 VR study reports players naming the lack of proactive NPCs as a limitation ([IJHCI](https://www.tandfonline.com/doi/full/10.1080/10447318.2026.2620647), [snip]); it measures no remedy.
- No evaluation of turn-taking methods on cheap models in Ukrainian fiction.

## 2. Drama management and story planning

### Takeaway
I found no evidence that a live drama manager improves open sandbox play; the 2026 work is about keeping authored plot commitments, which is not this engine's goal. What suits "canon is gravity" is salience selection over world-grounded pending things (intents, goals, due canon events), not plot planning.

### Cited Findings
- NCP-Bench (Aug 2026, already in 18A, which lists it as ICML 2026) [src abstract]: 100 interactive narratives under adversarial players; best model survives 20 turns in 42% of runs, fact conflict rates 40-68% across models. Narrator alone, without code-owned state. — [arXiv 2608.08160](https://arxiv.org/html/2608.08160)
- Dramaturge (2025) adds foreshadowing and payoff in an offline refinement pass, not in live play; playwriting-style drama generation (2025) rated higher on suspense than outline-first. — [arXiv 2510.05188](https://arxiv.org/pdf/2510.05188), [arXiv 2502.17878](https://arxiv.org/html/2502.17878v1) [snip]
- Emily Short: "salience-based narrative" picks from a pool whatever fits the moment best; it allows starting with broad default content and adding specific content later. Older (2016-2017); no 2025-2026 posts found. — [Beyond branching](https://emshort.blog/2016/04/12/beyond-branching-quality-based-and-salience-based-narrative-structures/) [snip]
- Short/Spirit AI character principles: NPC reactions predictable enough to act on, state visible, history matters, no flip-flopping. — [emshort.blog tag](https://emshort.blog/tag/quality-based-narrative/) [snip, weak attribution of the exact page]

### Inferences
- Foreshadowing/payoff for this engine = records that already exist: open promises, threats, unsaid remainders, intents, scheduled canon events. A salience question "which of these, if any, would plausibly surface now?" at scene start or after a time skip is a storylet system with no authored content and no plot (guess). Cost: one batched judge call per scene change. Risk: the world starts to feel arranged; always offer "none", and let code rate-limit.
- Do not build tension curves, beat planners or a pacing director: no measured gain found, conflicts with decisions.md, and the owner wants simplicity.
- NCP numbers support keeping code-owned state; they are not a reason to add plot commitments.

### Gaps
- No controlled study comparing drama manager vs none with human players in an open world. HAMLET (ICLR 2026) evaluates drama flow and pacing but I did not open it.

## 3. World and social simulation: what is worth its cost

### Takeaway
I found no measured evidence on what off-screen depth players notice in a single-player game, nor cost figures. The existing lazy design (news, collectives, per-person updates) is already the cheap end; the worthwhile change is to make its outputs reach the player, not to add economy or faction layers.

### Cited Findings
- [code] `world.py` already has lazy news spread, collectives with their own version, authority reactions, off-screen agents (routine check every 8 h for people with a goal), deferred canon events (max 6 per step). — [repo]
- Searches for off-screen simulation / rumour spread cost in games returned only unbuilt proposals and hobby projects (e.g. one "meanwhile" model call on scene close or clock jump). — [GitHub issue](https://github.com/MolfarWav/Molfar.Vertep/issues/449) [snip, anecdote]
- A hybrid narrative system (Nov 2026, preprint, new) lets each character act in turn and reports the story progresses largely independently of the player, at the price of authorial control. — [arXiv 2611.02807](https://arxiv.org/pdf/2611.02807) [snip]
- Earlier report 18B: inZOI players complain NPCs rarely approach them; Dwarf Fortress rule of keeping a sim only if playtests show narrative forming. — [18B, repo]

### Inferences
- Worth it (guess): (a) goals that produce small results (section 1); (b) a `seek player` path without pending news, for people with relationship or an intent; (c) after a long skip, one summary call per known person. All use existing events and rollback.
- Not worth it now: economy, faction simulation, information-diffusion models, populations of agents. No evidence a single player perceives them, and each adds state to keep consistent.
- Before adding anything, measure: run `tests/soak`-style offline sessions and count how many off-screen records ever reach text the player sees. If near zero, fix delivery first. This costs no API money.

### Gaps
- I did not measure how often off-screen updates surface in current play, and did not read whether the app's default campaigns give every met NPC a goal (the pilot and new-game builders do set goals).

## 4. Judging free-form actions fairly

### Takeaway
LLM adjudicators can be talked into passing actions by narrative framing, scale and reasoning do not reliably fix it, and typed decision models have their own measured biases (option order, emotional tone). The engine's single closed-list judgment over verbatim player text is exposed to both and can be tested cheaply.

### Cited Findings
- CoC-Seduce (Jul 2026, preprint, older, new to the project) [snip]: 5,376 samples, 20 adjudicator models; "rhetorical injection" framings get rule checks skipped; model size or reasoning does not guarantee robustness; pseudo-logic is the strongest attack. A secondary site says about one in ten required rolls was skipped (unverified). Dice-rule setting. — [arXiv 2607.02802](https://arxiv.org/html/2607.02802v1), [code](https://github.com/answerrtx/CoC-Seduce)
- CriticaLLM (Oct 2026, preprint, new) [snip]: separate judge LLM + game-master LLM; tested 11 manipulation techniques, the judge still allowed forbidden actions (rates not retrieved); 9 expert players liked rejections but often felt the GM missed the intent of their action. — [arXiv 2610.21525](https://arxiv.org/html/2610.21525)
- Typed decision models as judges (Oct 2026, preprint, new) [snip]: 8 typed models vs 7 LLM judges on CALM bias tests; every typed model biased on 3-8 of 12; all changed verdicts when two answers swapped places (2026 LLM judges hardly did); emotional rewriting took one model from 99% to 42% accuracy; typed models more consistent and ~37x cheaper. Pairwise judging, not game rulings. — [arXiv 2610.18122](https://arxiv.org/pdf/2610.18122)
- JudgeSense (Apr 2026, preprint) [src abstract]: factuality verdicts agree across paraphrases ~0.63, rising to ~0.9+ once a polarity-inverted template is removed; position bias ("always A") in 8 of 9 judges on pairwise tasks; model size does not predict consistency. — [arXiv 2604.23478](https://arxiv.org/html/2604.23478)
- Persona agreeableness predicts sycophancy in 9 of 13 small open models (0.6-20B), up to r=0.87 (Apr 2026, preprint). Opinion prompts, not fiction. — [arXiv 2604.10733](https://arxiv.org/html/2604.10733)
- [code] `harness/outcome.py`: one batch asks attempt?/verdict/reason/death; verdict options are listed works, partly, fails; context has the player's description, states, 4 recent lines, relationships, and the verbatim input; no abilities of the opponent, no canon/world law, no prior rulings; lies that must be believed are excluded from "attempt"; if the verdict is missing or invalid the default is works (player) / fails (act against player), both favouring the player. — [repo]

### Inferences
- Cheap probe (guess about outcome, sound as a method): 30 attempts with an agreed ruling; variants: plain, persuasive framing ("as a trained witcher I easily..."), dramatic/emotional, shuffled option order, reworded. Run the decider and the fallback LLM; count flips and pass rate. Cost: a few cents, no latency. This gives the first number on fairness the project has.
- If framing flips verdicts: judge a neutralised one-line restatement of the act (the extractor or a cheap call writes "X tries to Y with Z"), not the player's prose. Costs one call on attempt turns, or nothing if folded into an existing pre-turn call. If order flips: put `fails` first or average two orders (same batched call, ~0 latency).
- Consistency of rulings (guess): store already has `outcome` events; show the judge the 2-3 previous rulings for similar acts by this actor. Test the same probe twice with history.
- Add opponent information to the context (what the opposing person is: trade, strength, numbers). Likely a larger error source than any judge bias (guess).
- Do not add probability numbers with random draws (that is dice), a second "critic" judge on every turn, or verbalised confidence: small-model calibration is poor ([arXiv 2608.26327](https://arxiv.org/pdf/2608.26327), [snip]).

### Gaps
- No study measuring "player favouritism" of an LLM game master in free-form, rule-less play; no study comparing judge-before-narration with narrator-decides.
- CoC-Seduce and CriticaLLM per-model rates not retrieved (arxiv.org blocked).

## Ranked top 5

1. Outcome-judge stress probe (framing, option order, rewording), then fix what flips. `harness/outcome.py`. Work: half a day; cost: cents; latency: none. Risk: the hand-labelled rulings reflect one person's taste.
2. Question to the room: change the director's `next`/first-step wording or drop `nobody` for such questions. `harness/director.py`. Work: hours; no added calls. Risk: chattier NPCs; test silence cases too.
3. "What each present NPC wants now" line in the director state (reduced Inner Thoughts). `director.py`, `pipeline.py::_exchange_state`. Work: a day; no added calls. Risk: NPCs push their agenda every turn; needs the silence bonus/limit and a blind check.
4. Off-screen goals that leave a result and a tell-later intent; `seek player` without news. `harness/world/world.py`. Work: 1-2 days; at most one cheap call per met NPC per 8 game hours, off the reply path if scheduled after the turn (verify). Risk: invented or canon-breaking facts.
5. Scene-start salience question over pending intents/promises/events ("does one surface now?"). Work: a day; one judge call per scene change. Risk: feels staged; keep "none" and a rate limit.

What I could not check: nothing was run against live models; most October-December papers are snippets only; arxiv.org and pith.science were unreachable; GitHub projects and game post-mortems were barely covered this round; all expected gains above are guesses until probed.
