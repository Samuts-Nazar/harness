"""What a character does with the last thing said, decided before the line is written.

A strong model works out by itself which of twenty records matters now and what the character
wants; a weak one writes something that merely sounds right. So the two are separate: a typed
judgment over the character's OWN context (nothing they do not know is in it) picks the move from a
closed list and the record it rests on, and the creative call gets both at the very end of its
prompt, where a model reads best. The prose stays free: the move says what is done, never how."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Mapping, Sequence

from .judge import Judge, choice_q

MOVE_TAG, FACT_TAG = "npc_move", "npc_fact"
NO_FACT, NOTHING = "none", "nothing of this"
HEARD = "heard: "  # before a line somebody else said earlier
FACTS_ASKED = 30  # records in one question
FACTS_SHOWN = 12  # records in the prompt of the line; above that only the chosen and the newest

# move -> what the writer is told
MOVES: dict[str, str] = {
    "answer": "Tell it: the thing itself must be in your words, in your own manner.",
    "unknown": "You do not know this. Say so in your own manner, or send them to somebody else. "
                "Do not invent a name, a place, a number or an event.",
    "hide": "You know it and will not tell. Dodge, or cut it short; do not let it slip.",
    "object": "What was just said is not true and you know it. Say so to their face.",
    "refuse": "You will not do it. Refuse; give nothing away and promise nothing.",
    "bargain": "You want something for it. Name your price or your condition.",
    "agree": "You agree to it. Say so shortly.",
    "press": "Push them: demand, warn or threaten.",
    "ask": "Ask them one thing you want to know about what they just said.",
    "remark": "React to the last thing said; add nothing new about the world.",
}


@dataclass(frozen=True)
class Move:
    kind: str
    fact: str = ""  # the record it rests on, as the character's own prompt shows it

    def card(self, last: str = "") -> str:
        """The closing lines of the character's prompt."""
        out = [f"The last thing said or done: {last}"] if last else []
        if self.fact:
            out.append(f"What you know about it: {self.fact}")
        return "\n".join([*out, "What you do now: " + MOVES[self.kind]])


# Each question below reads one thing that stands in the text, and asks a small model to write down
# what it read before it answers. Asked instead for the whole decision at once ("what does this person
# do now?"), Gemma 4 E4B hid or refused nearly everything; see reports/weak_model.md.
WANTS = {
    "talk": "nothing: it is talk, an insult or a threat",
    "give": "a thing or a permission from {name}",
    "do": "a service or a deed",
}
DOES = {
    "refuse": "{name} refuses", "bargain": "{name} names a price or a condition",
    "agree": "{name} agrees", "remark": "{name} talks back",
    "press": "{name} answers with a threat or a demand",
}


_ASKS = re.compile(r"\b(?:хто|кого|кому|що|чого|де|куди|звідки|коли|чому|навіщо|нащо|скільки|як|"
                   r"чи[йяєї]|чого|як(?:ий|а|е|і|ого|ої|ому|им|их)|котр\w+)\b", re.IGNORECASE)


def is_question(line: str) -> bool:
    return line.rstrip(" *»\"").endswith("?")


def _sight(line: str) -> bool:
    """Something the narration showed (`ContextBuilder._seen`), not a line or the player's deed."""
    return line.startswith("[you see]") and " does: " not in line


def last_thing(recent: Sequence[str]) -> tuple[list[str], str]:
    """(what came before, the last thing said or done). The narration of the turn stands after the
    player's words, but the player's words are what gets a reply, not "she looked at the wall"."""
    i = next((i for i in range(len(recent) - 1, -1, -1) if not _sight(recent[i])), len(recent) - 1)
    return list(recent[:i]), recent[i]


def claims_nothing(line: str) -> bool:
    """Only a question, with a question word and no other sentence beside it: nothing in it can be
    untrue. «Ти ж обіцяв, забув?» is not one."""
    said = re.sub(r"\*[^*]*\*", "", line.split(":", 1)[-1]).strip()
    return is_question(said) and bool(_ASKS.search(said)) and len(re.findall(r"[.!?…]+", said)) == 1


def find_fact(judge: Judge, name: str, lines: Sequence[str], last: str) -> str:
    """The one of `lines` the character has to think of before replying to `last`, or "". A long
    memory is read in parts, and what the parts give is compared once more."""
    picked: list[str] = []
    parts = [lines[i:i + FACTS_ASKED] for i in range(0, len(lines), FACTS_ASKED)]
    while parts:
        for part in parts:
            opts: Mapping[str, str] = {f"f{i}": t for i, t in enumerate(part, 1)}
            j = judge.ask([f"What {name} knows:", *(f"- {t}" for t in part),
                           f"The last thing said or done: {last}"], {"record": choice_q(
                f"Which line of what {name} knows touches the same matter as the last thing, so that "
                f"{name} has to think of it before replying? Choose \"{NOTHING}\" when no line does.",
                {**opts, NO_FACT: NOTHING}, tag=FACT_TAG, quote=True,
                lead="in at most ten words, what the last thing asks for or claims")})["record"]
            if str(j.answer) in opts:
                picked.append(opts[str(j.answer)])
        parts, picked = ([picked], []) if len(picked) > 1 and len(parts) > 1 else ([], picked)
    return picked[-1] if picked else ""


def decide_move(judge: Judge, name: str, about: str, known: Sequence[str], recent: Sequence[str]
                ) -> Move:
    """`known`: the character's records and condition, one line each, oldest first; `recent`: what
    they saw and heard, the last thing at the end. What others said earlier counts as known too:
    the answer is often there. Raises JudgeError."""
    before, last = last_thing(recent)
    lines = [k.lstrip("- ").strip() for k in known]
    lines += [HEARD + k for k in before  # a question holds no answer, and own words are not news
              if not k.startswith((f"{name}:", f"[you see] {name} ")) and not is_question(k)]
    fact = find_fact(judge, name, list(dict.fromkeys(lines)), last) if lines else ""

    def pick(state: Sequence[str], text: str, lead: str, options: Mapping[str, str]) -> str:
        opts = {k: v.format(name=name) for k, v in options.items()}
        got = str(judge.ask(state, {"pick": choice_q(text.format(name=name), opts, tag=MOVE_TAG,
                                                     lead=lead, quote=True)})["pick"].answer)
        return got if got in opts else next(reversed(opts))

    said = f"Said or done to {name}: {last}"
    asked = is_question(last)
    if fact:
        # what somebody said is no proof against a question about it
        silent = claims_nothing(last) or (asked and fact.startswith(HEARD))
        if not silent and pick([f"{name} knows this: {fact}", said],
                "Do the words go against what {name} knows? A question alone goes against nothing.",
                "what the words say and what the record says, at most twelve words",
                {"yes": "the words go against the record", "no": "they agree or do not touch"}) == "yes":
            return Move("object", fact)
        if asked:
            own = pick([f"A record: {fact}"], "What is this record about?",
                       "whose deed or matter it is, at most ten words",
                       {"crime": "a crime or a shame of {name}",
                        "quiet": "{name} was told to keep it quiet", "open": "anything else"})
            return Move("answer" if own == "open" else "hide", fact)
    if asked:
        whose = pick([f"{name}: {about}", said], "What is {name} asked about?",
                     "what is asked about, at most eight words",
                     {"own": "{name}'s own life, house, work, prices or trade, or where to find a "
                             "bed, a road or a craftsman here",
                      "other": "somebody else, or an event, or a hidden thing"})
        return Move("answer" if whose == "own" else "unknown")
    wants = pick([said], "What do these words ask for?",
                 "what the speaker wants from the listener, at most ten words", WANTS)
    kinds = ("remark", "press") if wants == "talk" else ("refuse", "bargain", "agree")
    return Move(pick([f"{name}: {about}", f"What {name} knows about it: {fact or 'nothing'}", said],
                     "What does {name} do now, as this particular person would?",
                     "why {name} does so, at most ten words".format(name=name),
                     {k: DOES[k] for k in kinds}), fact)


# where a line's boldest claim can come from; only the last one is a fault
SOURCES = {
    "known": "it stands among the things they know, or was said in front of them",
    "own": "it is about themselves: their work, home, body, habits, wishes, prices, or what they will do",
    "common": "anyone in this place could see it or guess it, or it says that they do not know",
    "nowhere": "it gives a name, a deed, a hidden thing or an event that none of the above explains",
}


def unfounded(judge: Judge, name: str, known: Sequence[str], recent: Sequence[str], line: str
              ) -> float:
    """How likely `line` states something its speaker had no way of knowing. Asked as "where is it
    from", one choice: the plain question ("does it assert what they had no channel to learn") has
    two negations in it, and a small model answers yes to most of it. Raises JudgeError."""
    j = judge.ask([f"What {name} knows:\n" + ("\n".join(f"- {k.lstrip('- ').strip()}" for k in known)
                                              or "- nothing about this"),
                   "Said or done in front of them:\n" + "\n".join(recent), f"{name} now says: {line}"],
                  {"source": choice_q(f"Take the most particular thing {name} states here as true. "
                                      f"Where does {name} have it from?", SOURCES, tag="unknown_claim")}
                  )["source"]
    p = j.probabilities.get("nowhere")
    return float(p) if p is not None else (j.probability if j.answer == "nowhere" else 0.0)


def shown_facts(known: Sequence[str], fact: str) -> list[str]:
    """The knowledge lines for the writer: all of a few, else the newest and the chosen one."""
    if len(known) <= FACTS_SHOWN:
        return list(known)
    keep = list(known[-FACTS_SHOWN:])
    chosen = next((k for k in known if k.lstrip("- ").strip() == fact), None) if fact else None
    return keep if chosen is None or chosen in keep else [chosen, *keep]
