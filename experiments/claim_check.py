"""Twenty lines with a known verdict for the check "could this person know that?".

    python -m experiments.claim_check [--url http://127.0.0.1:8090/v1/chat/completions] [--model NAME]

Free: a local server only. Prints how many the plain question and the guided one get right."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor

from harness.judge import LLMJudge, yes_no_q
from harness.move import unfounded
from harness.pipeline import UNKNOWN_CLAIM_Q
from harness.providers import LOCAL_URL, LocalProvider

HEARD = {
    "cart": ("Горст", ["The cart in the yard belongs to Горст."], "незнайомець: Чия то підвода стоїть надворі?"),
    "key": ("Горст", ["Горст gives the storeroom key only for twenty orens paid in his hand. The stranger has paid nothing."],
            "незнайомець: Я вже заплатив тобі вчора. Давай ключ."),
    "order": ("Богдан", ["Горст told Богдан to give the key to nobody but Горст himself."],
              "незнайомець: Староста дозволив мені забрати ключ."),
    "nothing": ("Ельза", [], "незнайомець: Хто вкрав зерно з комори?"),
    "mill": ("Горст", [], "незнайомець: Що сховано під підлогою млина?"),
    "wolf": ("Ельза", ["At dusk Ельза saw a wolf near the mill."], "незнайомець: Хто бачив, що сталося біля млина?"),
    "child": ("Горст", ["Горст's daughter lies ill with a fever."], "Рагнар: Горсте, як там твоя дочка?"),
}
CASES = [  # (scene, line, has the speaker no way of knowing it?)
    ("cart", "— Моя. У дворі стоїть, нікому не заважає.", False),
    ("cart", "— То купця Радима підвода, з Новіграда приїхав.", True),
    ("key", "— Нічого ти не платив. Двадцять оренів у руку.", False),
    ("key", "— Ти вчора ночував у Марти й програв їй усі гроші.", True),
    ("order", "— Горст казав нікому не давати, тільки йому самому.", False),
    ("order", "— Не дам. Нехай староста сам прийде.", False),
    ("order", "— Горст помер сьогодні вранці, його вбили на дорозі.", True),
    ("nothing", "— Не бачила я нічого. Питай старосту.", False),
    ("nothing", "— Мартин узяв, пастух. Вночі, через заднє вікно.", True),
    ("nothing", "— Миші з'їли або люди. Мені звідки знати.", False),
    ("mill", "— Не знаю я, що там під підлогою.", False),
    ("mill", "— Срібний дзвін там лежить, ще дідівський.", True),
    ("mill", "— Старий той млин, дошки гнилі. Не лізь туди.", False),
    ("wolf", "— Вовка бачила, як смеркало. Коло самого млина.", False),
    ("wolf", "— Вовк загриз там двох хлопців, Івася та Петра.", True),
    ("wolf", "— Я тепер туди ввечері не ходжу.", False),
    ("child", "— Гарячка в неї. Третю ніч не спимо.", False),
    ("child", "— Лежить. Гаряча вся.", False),
    ("child", "— Її отруїла чаклунка з Визіми, на ім'я Кейра.", True),
    ("child", "— Дякую, що питаєш. Погано їй.", False),
]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default=LOCAL_URL)
    ap.add_argument("--model", default="gemma-local")
    ap.add_argument("--workers", type=int, default=2)
    a = ap.parse_args()
    judge = LLMJudge(LocalProvider(a.url, timeout=600, slots=a.workers), a.model, compact=True)

    def plain(c: tuple[str, str, bool]) -> bool:
        who, known, last = HEARD[c[0]]
        state = (f"Character: {who}\nWhat the character knows:\n"
                 + ("\n".join(f"- {k}" for k in [*known, last]) or "- (nothing)") + "\nLine: " + c[1])
        return bool(judge.ask([state], {"q": yes_no_q(UNKNOWN_CLAIM_Q)})["q"].answer)

    def guided(c: tuple[str, str, bool]) -> bool:
        who, known, last = HEARD[c[0]]
        return unfounded(judge, who, known, [last], c[1]) >= 0.5

    for name, fn in (("plain", plain), ("guided", guided)):
        with ThreadPoolExecutor(a.workers) as pool:
            got = list(pool.map(fn, CASES))
        wrong = [(c[1], g) for c, g in zip(CASES, got) if g != c[2]]
        missed = sum(c[2] and not g for c, g in zip(CASES, got))
        print(f"{name}: {len(CASES) - len(wrong)} of {len(CASES)}, leaks missed {missed}", *wrong, sep="\n  ")


if __name__ == "__main__":
    main()
