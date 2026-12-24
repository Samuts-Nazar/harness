# Player experience and adjacent fields (notes, 2026-12-24)

Read-depth tags: **[FULL/PART]** = paper text opened (via Hugging Face); **[ABS]** = abstract only; **[SEARCH]** = only the search tool's model-written summary of snippets, so treat numbers as unverified. `arxiv.org` and `eis.ucsc.edu` were blocked by the session network, so most items are [SEARCH].

**Novelty:** I found nothing relevant to player experience that is confirmed new since October 2026. Everything below is older but, as far as a grep of `reports/research/` shows, not used there. Exceptions already known from 18B: outcome-before-prose, "failure must be allowed", NPC initiative, chronicle/story sifting, long-horizon drift.

## KQ1. What studies with people say (agency, immersion, trust, errors, typing, waiting, suggestions, interrupt/correct)

### Takeaway
The evidence is small-sample and short-session, with nothing on solo text RPG play over months. The most usable points: free text raises engagement but also effort (so keep free text plus optional suggestions); players value NPCs with their own motives who do not placate them, and some forward nudging; very short waits are not automatically better, but the evidence stops around 20 s.

### Cited Findings
- **ChatRPG, solo LLM game master, within-subject v1 (single prompt) vs v2 (narrator + archivist agents), N=12.** Preprint, 2025 [PART]. v2 scored higher on Immersion (1.64 to 2.42, p=.034), Curiosity (1.83 to 2.57), Mastery (0.68 to 2.33), "likely to play again" (p=.050). Autonomy, Story-adapted and Engaging-NPCs differences were not significant. Interview themes: v1 too permissive; a player praised NPCs that "have their own motivations and doesn't just placate me"; v2 prevented stalemate by nudging toward goals and asking how to proceed; players disliked v1 adding actions they did not intend (a trip while kicking a ball); a minority preferred v1's rich passive description. Authors report that content filters interrupted combat and reduced agency, and that small N limits power. OpenAI models, D&D combat, one-off sessions. — [Source](https://huggingface.co/papers/2502.19519)
- Same paper, interview limits as summarised by search: story drifted from player intent, incoherent replies, forgotten just-picked-up items; all participants still wanted to play again [SEARCH]. — [Source](https://arxiv.org/pdf/2502.19519)
- **Free text vs preset options for NPC dialogue** (2026 preprint) [SEARCH]: LLM free-input condition had higher cognitive load and no significant gain in overall experience; authors suggest a hybrid. Generation and input modality changed together, so typing is not isolated. — [Source](https://arxiv.org/pdf/2604.10107)
- **Quest of Aivengarde** (FDG '26, N=64, between-subject, four talk styles) [SEARCH]: with full conversational freedom players spent far more time talking to characters. — [Source](https://www.sdu.dk/en/forskning/sdumetaverselab/news/when-npcs-talk-back)
- **Latency in text LLM use** (CHI 2026) [SEARCH]: participants waiting 2 s rated outputs less thoughtful and useful than those waiting 9 s or 20 s; interaction behaviour was robust to latency and varied by task. Not a game. — [Source](https://arxiv.org/pdf/2604.06183)
- **Latency in voice agents** (CUI 2025) [SEARCH]: beyond about 4 s delay hurt perception; spoken fillers improved perceived latency at 4.0 s and 6.5 s. This points the other way from the text study; modalities differ. — [Source](https://arxiv.org/html/2507.22352v1)
- **AI Dungeon replay, qualitative, N=10** (ICIDS 2023) [SEARCH]: drivers of replay were narrative closure, incoherence, and expectation of variation. — [Source](https://unpaywall.org/10.1007%2F978-3-031-47655-6_24)
- **LLM companions, long-horizon synthetic audit** (Salesforce, preprint 2026-07) [ABS]: no model or memory setting reliably kept persona and history; history-question accuracy averaged 44.4%. Model benchmark, not a player study. — [Source](https://huggingface.co/papers/2607.28818)
- Agent-mediated text conversation: a 2026 taxonomy paper cites Corti & Gillespie (2016) that people initiate repair less in text, and less again when they know words are agent-generated [SEARCH]. — [Source](https://arxiv.org/pdf/2608.13604)

### Inferences
- **Suggestions** (`harness/assistant.py`, `app/static/app.js` already shows 2-3): keep them optional and never auto-send, as now. Measure whether they are used; do not replace free text with a menu. Cost: a counter in the log. Risk: always-visible chips may steer play toward the model's "nice" options (guess).
- **Waiting** (`harness/streaming.py`, `pipeline.py`): no study supports spending work only to cut a 7 s wait; 30 s is outside all evidence found. A cheap improvement is an immediate in-world sign that the input was accepted (the player's own action rendered, a "who is about to answer" cue). Do NOT add generated filler prose: it adds tells and can contradict the outcome judge. Test: log time-to-first-word and abandoned or skipped turns in one's own play.
- **Errors and repair:** because people under-initiate repair with agents, the one-tap "model error" and "how does he know that?" controls in `decisions.md` are worth keeping visible. Guess: a one-tap reason list ("wrong fact", "out of character", "acted for me", "repeats") would be used more than a typed explanation, which `decisions.md` currently requires. Small UI change; measure use.
- **Player-voice hijack** is supported as a complaint by the ChatRPG interviews; keep `player_guard.py` strict.
- **Nudging:** "do not push the player" and "world never stalls" are compatible if the pressure comes from NPC and world events, not the narrator asking "what do you do?".
- **Narrator trust with months of play:** the failure that will show first is forgotten shared history, so a recall regression set (questions about own events from a synthetic long log) is more valuable than another immersion feature.

### Gaps
- No study found on the effect of interrupting a character, of retroactive interruption, or of stop-vs-interrupt in text. The project's own trial is the only route. — [search showing only voice-engineering material](https://arxiv.org/html/2606.19595)
- No study found that isolates typing burden on phones in role-play, or measures tolerance beyond about 20 s.
- Nothing on trust in an LLM narrator over weeks. Nothing on Ukrainian-language players.

## KQ2. Tabletop game mastering and improvisation: what transfers without rules

### Takeaway
Transferable craft is mostly structural and prompt-free: open with a recap and the current situation, fail forward with a concrete consequence, prepare "secrets" that can surface anywhere, keep a few threats that advance near the player, and give attention to quiet characters. It is practitioner advice, not measured evidence.

### Cited Findings
- Pathfinder 2e GM Core (publisher rulebook, practitioner) [SEARCH]: open a session by recapping and establishing where characters are; track spotlight because attention drifts to the most outgoing; "fail forward" means progressing the story instead of "that didn't work". — [Source](https://2e.aonsrd.com/rules/552-running-a-session)
- Alexandrian, "Failure for the Beginning GM" (blog) [SEARCH]: on failure, attach a significant consequence; a handful of categories cover most fail-forward cases; argues against never letting players fail. — [Source](https://thealexandrian.net/wordpress/46186/roleplaying-games/failure-for-the-beginning-gm)
- Alexandrian on pacing, as summarised [SEARCH]: pacing is choosing when to end a scene, how to start the next, and how fast it plays. — [Source](https://thealexandrian.net/wordpress/tag/tips-for-the-beginning-gm)
- Sly Flourish, *Lazy Dungeon Master* (2012, CC licensed; author says some advice is dated) [SEARCH]: before a session, review the characters, make a strong start, write about a dozen one-line "secrets and clues" not bound to a place. — [Source](https://slyflourish.com/the_lazy_dungeon_master_cc.html)
- Sly Flourish on "fronts": threats that are too big, far or hidden may never pay off for players. — [Source](https://slyflourish.com/looking_back_on_fronts.html) [SEARCH]
- Acharya, Mateas, Wardrip-Fruin (IEEE CoG 2021, peer reviewed): GM interviews coded into improvisation techniques. I could not open the technique list. — [Source](https://ieee-cog.org/2021/assets/papers/paper_164.pdf) [SEARCH]

### Inferences
- **Scene ending and scene start** (`harness/director.py`, `world/`): add one typed question, "has this scene run out?", and on yes skip time to the next thing that matters in one or two sentences. Gain: less filler, fewer averaged turns, natural stopping points. Cost: one cheap call per N turns, or a code rule (N turns with no state change). Risk: skipping something the player wanted; make it an offer the player can decline. Test: replay recorded logs and mark where a human would cut.
- **Secrets list** (world data, `belief.py` / `facts.py`): a small store of true unrevealed facts attached to people or threads, not to places, that NPCs may let slip when channels allow. Gain: concrete content that counters bland NPC replies. Cost: generate offline at campaign start; no per-turn call. Risk: knowledge leaks, so each secret needs a holder and must pass the existing channel check.
- **Threat scale:** pair the planned canon calendar with near consequences (a price, a neighbour, a missing person); large war events reach the player only through those.
- **Spotlight without a party:** here it means rotating which known NPC gets initiative. A code counter "days or turns since this person did something on their own" fed to the director; no model call. This also addresses mute NPCs.
- **Player goals:** ask rarely and out of character, or derive from the play-style note in `decisions.md` (switchable, editable). Do NOT build XP, clocks visible to the player, or any roll; the threats are hidden state.

### Gaps
- No empirical study found comparing GM techniques by player outcome; no International Journal of Role-Playing result on recaps or consequences surfaced. No improv-theatre research opened.

## KQ3. Adjacent fields (historical/literary simulation, narratology, memory, conversation analysis, life sims)

### Takeaway
The strongest borrowable ideas are from cognitive narrative memory (events are remembered by boundaries and cues) and conversation analysis (repair, turn allocation). I found no usable evidence from living-history methods and little from life sims beyond commentary.

### Cited Findings
- Narrative event segmentation: cued recall is worse when an event boundary (e.g. "an hour later") separates cue and target (Ezzyat & Davachi 2011, as summarised) [SEARCH]; related work reports boundaries are remembered better than middles and that segmentation benefits persisted up to a month. — [Source](https://pmc.ncbi.nlm.nih.gov/articles/PMC4451827), [Source](https://pmc.ncbi.nlm.nih.gov/articles/PMC3821069)
- Conversation analysis treats repair as multi-turn and prefers self-repair over other-repair; current agents handle user-initiated repair poorly (EMNLP 2025, Dutch data) [SEARCH]. — [Source](https://aclanthology.org/anthology-files/pdf/emnlp/2025.emnlp-main.1168.pdf)
- LLMs can spot suspense-inducing text but cannot estimate its level or track its build-up as people do (preprint 2025) [ABS, from search listing]. — [Source](https://huggingface.co/papers/2508.15794)
- Emergent-narrative commentary and older work: players attach to named characters with autonomy and retell their stories (Crusader Kings II analysis, ICIDS 2015) [SEARCH]. — [Source](https://link.springer.com/10.1007/978-3-319-27036-4_25)

### Inferences
- **Memory records** (`harness/memory.py`, `eventlog.py`): close an "episode" on time skip, place change or cast change and retrieve by episode plus cue (person, place, object) rather than by isolated line. It also gives the unit for recaps and prompt compaction (the ~100k-character NPC prompts). Cost: code only for boundaries, one cheap summary call per closed episode. Risk: summaries launder errors; keep source links, as now. Test: recall questions on a synthetic long log, with and without episodes.
- **Unaddressed questions:** conversation analysis's turn-allocation order (addressed person, else someone self-selects, else the speaker continues) is a free code rule for `director.py`: if a question is unaddressed, the director must pick one responder or an explicit "nobody answers, because X". This is my application of textbook CA; I did not open a CA source for that rule.
- **Do NOT** ask a cheap model to score suspense or "is this exciting" as an automatic quality measure; track structural things in code (open threads, days since an NPC initiative, consequences still unresolved).
- **Life sims:** the transferable part is named people who act unprompted and can be retold; needs meters and schedules as player-visible mechanics are out of scope.

### Gaps
- Living-history and historical-empathy methods: not searched in depth, no finding. Computational narratology beyond the above: not covered. TEI and IUI: nothing surfaced.

## KQ4. Returning after a break, recaps, long-term motivation, healthy limits, phone reading

### Takeaway
No controlled recap study was found, yet practice and memory research both favour a short, cue-based "where you are" on return; the app has none today. On motivation, the only rigorous longitudinal data (AI companions) warn that relationship-seeking behaviour raises wanting while liking falls, so the engine should not be designed to pull the player back.

### Cited Findings
- **Returning to long single-player games** (Hammad et al., CHI 2021, autobiographical design, four games) [SEARCH]: return is under-studied; a "Pivot Point" moment that reminds the player of their expert self propels the return. — [Source](https://ilab.ucalgary.ca/publications/chi-2021-hammad/)
- **Ending a session** (CHI PLAY 2024, interviews n=16 + survey n=111) [SEARCH]: good exits come with closure and the player's own agency; clear structure and exit points make leaving easier. — [Source](https://arxiv.org/pdf/2406.00189)
- **Kirk et al., longitudinal RCTs, N=3,534, four weeks** (preprint, v2026-08) [ABS]: relationship-seeking models had immediate but declining appeal while attachment and intention to return grew; no psychosocial health benefit; non-linear dose response. Companion chat, not fiction games. — [Source](https://huggingface.co/papers/2512.01991)
- **Need satisfaction and behaviour** (preprint 2026: 30 days of logs from 555 US players; ~102k PowerWash sessions) [SEARCH]: autonomy, competence, relatedness experiences only weakly predict actual play. — [Source](https://vuorre.com/bibliography/files/N3UGW4CS/ballou-etal_2026_all-bang,-little-buck-need-related-expe.pdf)
- **Screen reading** [SEARCH]: a 2025 network meta-analysis ranks smartphones lowest for comprehension (after paper, tablet, e-reader, computer); a researcher quoted by Macquarie says immersed narrative reading is less affected. — [Source](https://pmc.ncbi.nlm.nih.gov/articles/PMC12292703), [Source](https://lighthouse.mq.edu.au/article/january-2024/screen-test-paper-still-wins-in-the-reading-stakes)

### Inferences
- **Return card** (`app/server.py`, `app/static/app.js`): on reopening after more than about a day of real time, show 3-5 lines built from the log: where and when in the world, who is present and the last thing each said or asked, what the player character said they intended, one open thread. Only from records the character has (same function as the assistant's knowledge filter). The last few real lines verbatim, on top. Cost: mostly code; optional one cheap call to phrase it. Risk: a generated recap inventing or leaking facts, so prefer quoting records. Test: after a 3-day gap, try to continue with and without it.
- **"Who is this?" on tap** for names (already an idea in `decisions.md`, tappable names): the cheapest cue-based recall for a months-long life.
- **Closure:** offer a soft end at scene boundaries ("night falls; stop here?") and a short chronicle entry. Do NOT add streaks, notifications, NPCs who miss the player or guilt on absence; the world already stops in the background.
- **Phone layout** (guess, not evidence): short paragraphs, speaker clearly marked, adjustable size and theme, never auto-scroll past unread text. Check `style.css` by eye on the owner's phone.
- **Do not optimise for minutes played.** For one owner, a one-line optional "was this session good?" plus `ratings.py` gives better signal than any engagement proxy.

### Gaps
- No controlled study of recaps in games or fiction apps, none of multi-month solo play motivation, nothing on usage limits as an intervention. Solo journaling RPGs: only blogs and one solo board game motivation study ([Tampere](https://tuni.fi/playlab/?p=7139)). Paragraph length and line spacing on phones: nothing found.

## KQ5. Voice, images, sound

### Takeaway
Weak, small-sample evidence that narration and images raise immersion, mostly in VR or room-scale systems and against latency complaints. Not worth revisiting for version one; if ever, try device-side read-aloud first.

### Cited Findings
- **Storycaster** (CHI 2026, room-scale, N=13) [SEARCH]: narrator and audio rated most impactful; complaints were latency and image resolution. — [Source](https://arxiv.org/pdf/2510.22857)
- **AIsop** (IEEE VR 2024 poster, VR storytelling) [SEARCH]: visuals helped immersion and comprehension. — [Source](https://discovery.ucl.ac.uk/10190409/1/IEEEVR2024_Poster_Storytelling.pdf)
- **Steam review analysis** (preprint 2026-08) [SEARCH]: reviewers said robotic AI voices broke immersion and flagged errors in AI text, especially translations. — [Source](https://arxiv.org/pdf/2608.11539)

### Inferences
- Voice: the only zero-infrastructure test is the phone browser's built-in speech synthesis behind a button (roughly an hour of work, no money; Ukrainian voice availability and quality on the owner's phone is unverified). A poor voice is worse than none.
- Images: per-scene generation costs money and latency, and risks Witcher-game visuals leaking into a books-only canon (guess). Do not.
- Ambient sound: no evidence found.

### Gaps
- No study of text-only vs voiced or illustrated versions of the same solo text RPG; no Ukrainian TTS evaluation done here; costs of TTS or image APIs not checked.

## Ranked top 5 and what was not checked

### Takeaway
Ranked by expected value for one long-playing person against added machinery. All are judgement calls on thin evidence.

### Cited Findings
1. **Return card from the log**, quoting real records (KQ4; [Hammad](https://ilab.ucalgary.ca/publications/chi-2021-hammad/), [segmentation](https://pmc.ncbi.nlm.nih.gov/articles/PMC4451827)). Small, mostly code.
2. **NPC initiative and unaddressed-question rule** in the director: code counter plus forced responder-or-reason (KQ2, KQ3; [ChatRPG](https://huggingface.co/papers/2502.19519), [spotlight](https://2e.aonsrd.com/rules/552-running-a-session)). Small; touches a known pain.
3. **Scene ending and soft stopping point**: detect an exhausted scene, offer a time skip, write an episode record that also serves memory and recap (KQ2-4; [exits](https://arxiv.org/pdf/2406.00189)). Medium.
4. **Holder-bound secrets list** prepared at campaign start (KQ2; [Sly Flourish](https://slyflourish.com/the_lazy_dungeon_master_cc.html)). Medium; guard against leaks.
5. **Measure in real play**: time to first word, suggestion use, "model error" reasons (one-tap), recall questions on a long log, one-line session rating (KQ1; [companion drift](https://huggingface.co/papers/2607.28818)). Small; without it 1-4 cannot be judged.

Not worth doing: voice/images now; engagement hooks; LLM "excitement" scoring; filler prose to hide latency; replacing free text with choices.

### Inferences
- The most valuable next step is probably a week of the owner actually playing with logging, because published studies cannot answer the months-long question (guess).

### Gaps
- `arxiv.org` and `eis.ucsc.edu` were unreachable (network setting of this session), so the CHI 2026 latency paper, the free-text-vs-options paper, the exit study, the GM technique papers and Storycaster should be opened before any number is quoted as verified.
- Not covered: DiGRA/TEI/IUI proceedings systematically, Analog Game Studies and IJRP articles, improv research, living history, computational narratology, voice/image costs.
