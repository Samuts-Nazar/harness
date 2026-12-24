"""Model stacks: an offline scripted Ukrainian fake (default), the live OpenRouter stack and the
local stack (one model on a local llama.cpp server, docs/local-llm.md)."""
from __future__ import annotations

import json
import os
import re
import threading
from dataclasses import replace

from harness.judge import (
    DecisionJudge, EscalatingJudge, FakeJudge, FallbackJudge, LLMJudge,
    fake_needs_narration,
)
from harness.chatgpt import PREFIX, Account, ChatGPTProvider, Routed
from harness.director import EXCHANGE_HEADER, NOBODY, PLAYER_FLOOR
from harness.npcgen import PORTRAIT_PREFIX
from harness.pipeline import ModelConfig
from harness.policy import DEFAULT_JUDGE_FIRST, FALLBACKS, Spend
from harness.providers import LOCAL_URL, LocalProvider, Messages, OpenRouterProvider, ProviderError

from .campaigns import Stack


NARRATIONS = [  # (text, observable actions); who speaks is decided by the director (fake rules below)
    ("Дощ барабанить по ґонту, і корчма ніби стискається навколо вогнища. Кремезний сивий чоловік "
     "обтрушує мокрий плащ і довго, оцінююче дивиться на меч біля твоєї руки.",
     ["Горст looks at Рагнар's sword"]),
    ("Жінка в темній хустці нервово м'яє фартух. За сусіднім столом хтось замовкає й прислухається, "
     "а вогонь у каміні тріскає, кидаючи тіні на стіни.", ["Ельза leans closer to the table"]),
    ("Кремезний сивий чоловік кладе на стіл важкий шкіряний кошіль. Глухо дзенькає метал, і жінка "
     "в темній хустці різко підводить очі, ніби це дзенькання вдарило її.",
     ["Горст puts a leather purse on the table"]),
]
LINES = {
    "Горст": [
        "Ти відьмак, так? Не відповідай, бачу по очах. Слухай уважно: вже п'яту ніч на млині "
        "щось виє, і двох наших хлопців знайшли біля греблі. Я дам тобі п'ятдесят оренів, і ще "
        "п'ятдесят, коли повернешся з доказом. Більше в громади немає.",
        "Аванс тридцять оренів. Решту отримаєш у Брідках, від мене особисто. Скажи тільки, що "
        "тобі потрібно: срібло, пастки чи люди, і хлопці все знайдуть до світанку.",
    ],
    "Ельза": [
        "Не слухай його, відьмаку. Він торгується з нами ще до того, як щось зробив. Млин мій, "
        "і я знаю, що там живе. Прийди туди сам, до світанку, і я розповім те, чого він не "
        "скаже при людях.",
        "Тридцять, а як же. Тільки гроші нічого не вирішують, бо чудовисько на млині не питає, "
        "скільки йому заплатили за твою голову, відьмаку.",
    ],
}
SUGGESTIONS = [
    "*кладе руку на руків'я меча*", "Скільки саме ви готові заплатити?",
    "*мовчки оглядає корчму*", "Розкажіть про млин докладніше.",
    "*відсуває кошіль назад*", "Я йду туди сам, до світанку.",
]
GENERIC_LINES = ["Гм. Чого тобі, чужинцю?", "Я вже все сказав. Іди своєю дорогою."]
LOOKS = {  # what the offline stack "reads" from a character file when there is one
    "label": "юнак із золотими очима та мечем",
    "observable": [{"category": "appearance", "item": "golden eyes"},
                   {"category": "appearance", "item": "black claws"}],
    "hidden": [{"category": "appearance", "item": "scars across the back"}],
}
FACTS = [
    "Горст offers the witcher fifty orens and as much again for proof",
    "Ельза urged Рагнар to come to the mill before dawn",
    "Горст put a purse with the advance on the table",
]
CHANGES = [  # one state change per extractor call, then none (the scripted state stays valid)
    {"character": "player", "category": "internal", "op": "add", "item": "wary",
     "observable": False, "source": "narration"},
    {"character": "player", "category": "inventory", "op": "add", "item": "purse with the advance",
     "observable": True, "source": "narration"},
]


PORTRAIT_REPLY = """```yaml
core: A plain working person who owes the world a little and says so only in numbers.
stances:
  - id: wary
    rung: [stranger, client]
    does: Answers what is asked, names the price first, keeps a counter or a tool between them.
    sounds: Short and dry; «добродію» as distance.
    examples: ["— Це коштує два гроші.", "— Питайте прямо, добродію."]
  - id: easy
    rung: [ally, close]
    does: Jokes about the trade and the authorities, helps without asking why.
    sounds: Slow, warm, plain words.
    examples: ["— Сідай, поговоримо."]
  - id: soft
    rung: [lover]
    does: Quiet, rough tenderness shown in small deeds.
    sounds: Few words, low.
switches:
  - id: paid_fair
    trigger: Did the player pay fairly without haggling?
    warmth: 0.2
    trust: 0.2
  - id: helped
    trigger: Did the player help with the work without being asked?
    warmth: 0.3
    trust: 0.4
  - id: mocked
    trigger: Did the player mock the person or their trade?
    warmth: -0.4
    trust: -0.2
hidden: Keeps a small secret about money.
leaks:
  - Glances at a bundle under the counter.
voice: Lines of about eight words; numbers first.
never: Never begs and never names the secret.
```"""


class FakeUk:
    """Scripted offline provider, Ukrainian text, any number of turns (it cycles). Thread-safe, so
    the engine's parallel turn runs on it too."""

    parallel_ok = True

    def __init__(self) -> None:
        self.n = {"narrator": 0, "extractor": 0, "actions": 0}
        self.lines: dict[str, int] = {}
        self.calls: list[tuple[str, Messages]] = []
        self._lock = threading.Lock()

    def complete(self, model: str, messages: Messages) -> str:
        sys = messages[0]["content"]
        with self._lock:
            self.calls.append((model, messages))
            if sys.startswith(PORTRAIT_PREFIX):  # a short portrait (portraits task 5)
                return PORTRAIT_REPLY
            if "turn assistant" in sys:  # suggestions: a different set every call
                i = self.n.setdefault("assistant", 0)
                self.n["assistant"] = i + 3
                return "\n".join(SUGGESTIONS[(i + k) % len(SUGGESTIONS)] for k in range(3))
            if "narrator" in sys:
                text, _ = NARRATIONS[self.n["narrator"] % len(NARRATIONS)]
                self.n["narrator"] += 1
                return text
            if "observable actions" in sys:
                _, acts = NARRATIONS[self.n["actions"] % len(NARRATIONS)]
                self.n["actions"] += 1
                return "\n".join(acts)
            if "List every OTHER person" in sys:  # the scene cast review: nobody walks in
                return "none"
            if "You help write characters" in sys:  # manner notes (task 15)
                return "Говорить повільно, зважуючи слова.\nЧасто озирається на двері."
            if "translate" in sys:
                body = json.loads(messages[1]["content"])
                return json.dumps([TRANSLATIONS.get(t, t) for t in body], ensure_ascii=False)
            if "character sheet" in sys:  # the look of the player character (task 14)
                return json.dumps(LOOKS, ensure_ascii=False)
            if "fact extractor" in sys:
                i = self.n["extractor"]
                self.n["extractor"] += 1
                keys = re.search(r"<one of: ([^>]*)>", messages[1]["content"])
                keys = keys.group(1).split(", ") if keys else ["narration"]
                src = "narration" if "narration" in keys else keys[0]  # no narration: just talk
                diff = {"new_facts": [{"content": FACTS[i % len(FACTS)], "source": src,
                                       "notability": 0.4}],
                        "state_changes": [{**CHANGES[i], "source": src}] if i < len(CHANGES) else []}
                return json.dumps(diff, ensure_ascii=False)
            name = sys[8:].split(".")[0]
            lines = LINES.get(name, GENERIC_LINES)  # any other cast (the Vizima campaign)
            i = self.lines.get(name, 0)
            self.lines[name] = i + 1
            return lines[i % len(lines)]

    def stream(self, model, messages):  # type: ignore[no-untyped-def]
        yield self.complete(model, messages)


TRANSLATIONS = {
    "steel sword": "сталевий меч", "old scar under the shirt": "старий шрам під сорочкою",
    "wary": "насторожений", "purse with the advance": "кошіль з авансом",
    "Witchers hunt monsters for coin.": "Відьмаки полюють на чудовиськ за гроші.",
    "For the fifth night in a row something has been howling at the old mill by the dam; two "
    "village boys were found dead by the dam.": "Вже п'яту ніч поспіль на старому млині біля "
    "греблі щось виє; двох хлопців з села знайшли біля греблі мертвими.",
    "The mill belonged to the miller whose widow Ельза still lives nearby.":
        "Млин належав мірошникові, чия вдова Ельза досі живе поруч.",
    "You, Рагнар, came to Брідки looking for work and a bed.":
        "Ти, Рагнар, прийшов у Брідки, шукаючи роботу й нічліг.",
}


def _forms(option: str) -> list[str]:
    """The ways a narration may refer to an option "Name (what is seen)": either part."""
    name, _, rest = option.partition(" (")
    return [name.lower(), rest.rstrip(")").lower()] if rest else [name.lower()]


def fake_judge() -> FakeJudge:
    """Offline judge: no leaks, no speech, not salient, neutral attitudes; the director picks the
    characters the narration names (the first named speaks first)."""
    def first(q, state):  # type: ignore[no-untyped-def]
        text = " ".join(state).split("Narration:")[-1]
        low = text.lower()
        hits = sorted((low.find(f), c) for c, n in q.options.items() if c != "nobody"
                      for f in _forms(n) if f and f in low)
        return hits[0][1] if hits else "nobody"

    def next_floor(q, state):  # type: ignore[no-untyped-def]
        """Living exchange: the first NPC the narration names speaks, then the player's turn."""
        if any(str(x).startswith(EXCHANGE_HEADER) for x in state):
            return PLAYER_FLOOR
        narration = [x for x in state if str(x).startswith("Narration:")]
        npcs = q.__class__(q.kind, q.text, {c: n for c, n in q.options.items()
                                            if c not in (PLAYER_FLOOR, NOBODY)}, tag=q.tag)
        got = first(npcs, narration)
        return got if got != NOBODY else next(iter(npcs.options), NOBODY)

    return FakeJudge({
        "attitude_direction": "neutral", "relationship_magnitude": 0,
        "director_first": first,
        "director_next": next_floor,
        "director_narration": fake_needs_narration,
        "director_also": lambda q, st: any(
            f in " ".join(st).split("Narration:")[-1].lower()
            for f in _forms(q.text.split(" also ")[0].removeprefix("Would "))),
    })


def fake_stack() -> Stack:
    return Stack(FakeUk(), fake_judge(), ModelConfig("narrator", "npc", "extractor", "judge"))


def live_stack(budget: float = 0.25, writer: str | None = None) -> Stack:
    """The defaults of harness/policy.py (task 9): luna narrator and NPC, deepseek extractor,
    d1-ultra first judge (pplx-decider as its fallback), luna as the escalation judge.
    `writer`: another model for everything the player reads (narrator, NPCs, suggestions)."""
    from dotenv import load_dotenv

    load_dotenv()  # network and secrets only with --live; the key is never printed
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key:
        raise SystemExit("--live needs OPENROUTER_API_KEY (env or .env)")
    spend = Spend(budget)
    import uuid

    # one session id per run: OpenRouter routes the whole session to the same endpoint, so the
    # prompt cache of the long, stable prompt prefix is hit (task 19)
    provider = OpenRouterProvider(key, spend=spend, session_id=f"harness-{uuid.uuid4().hex[:16]}")
    models = ModelConfig.live()
    if writer:
        models = replace(models, narrator=writer, npc=writer, assistant=writer, reader_fallback=writer)
    first = FallbackJudge(DecisionJudge(key, DEFAULT_JUDGE_FIRST, spend=spend),
                          DecisionJudge(key, FALLBACKS["judge_first"], spend=spend))
    judge = EscalatingJudge(first, LLMJudge(provider, models.judge, models.judge_fallback))
    return Stack(provider, judge, models, spend, live=True)


def chatgpt_stack(account: Account, budget: float = 0.25, writer: str | None = None) -> Stack:
    """The player's ChatGPT plan writes everything the player reads. The small judgments and the
    extraction go to the cheap OpenRouter models when there is a key (they are many, and the plan has
    a limit); without a key they stay on the plan too, on its small model.

    No fallback from the plan to a paid model, and no fast-lane timeout: an abandoned call would be
    paid from the plan as well."""
    from dotenv import load_dotenv

    load_dotenv()
    try:
        catalog = account.models()
    except ProviderError as e:
        raise SystemExit(getattr(e, "told", "") or "ChatGPT зараз не відповідає. Спробуйте пізніше.") from None
    slugs = [m["slug"] for m in catalog]
    w = PREFIX + (writer if writer in slugs else slugs[0])
    plan = ChatGPTProvider(account, efforts={m["slug"]: m["efforts"] for m in catalog})
    if os.environ.get("OPENROUTER_API_KEY"):
        s = live_stack(budget)
        return replace(s, provider=Routed(plan, s.provider), fast_timeout=None, models=replace(
            s.models, narrator=w, npc=w, assistant=w, narrator_fallback=None, npc_fallback=None,
            assistant_fallback=None))
    small = next((PREFIX + x for x in slugs if re.search(r"luna|mini|nano", x)), w)
    return Stack(plan, LLMJudge(plan, small), ModelConfig(w, w, small, small, assistant=w, reader=small),
                 plan.spend, live=True, fast_timeout=None, local=True)


LOCAL_MODEL = "gemma-local"  # the server's --alias (docs/local-llm.md)
LOCAL_TIMEOUT_S = 120.0  # a narrator call with a long prompt: ~10 s prefill + 300 words at ~27 tok/s


def local_stack(url: str = LOCAL_URL, model: str = LOCAL_MODEL, *,
                timeout: float = LOCAL_TIMEOUT_S) -> Stack:
    """Every role on the one model of a local server. Typed judgments go to that model as an
    LLMJudge (no hosted decision model); no key, no network, no cost.

    No fallbacks and no fast-lane timeout: the server holds one model, so a retry or an abandoned
    call only adds load to its two slots (an abandoned call keeps running there). A call is bounded
    by the provider's read timeout (`timeout`) instead, and is not retried after it."""
    provider = LocalProvider(url, timeout=timeout)
    r = model
    models = ModelConfig(r, r, r, r, assistant=r, reader=r)
    return Stack(provider, LLMJudge(provider, r, compact=True), models, provider.spend,
                 live=True, fast_timeout=None, local=True)
