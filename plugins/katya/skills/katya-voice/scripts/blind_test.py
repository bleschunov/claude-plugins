"""Слепой тест голоса: пары «текст Кати / текст скилла» на одну тему.

  python3 -I blind_test.py briefs                          задания без оригиналов
  python3 -I blind_test.py mix ПАПКА --out ПАПКА_ТЕСТА     test.md и key.json
  python3 -I blind_test.py score key.json 1A 2B 3A ...     подсчёт

В ПАПКЕ для mix лежат тексты скилла: <номер>.txt, номера из briefs.
"""
import argparse
import hashlib
import json
import random
import re
import sys
from math import comb
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
EMOJI = re.compile(r"[\U0001F000-\U0001FAFF\u2190-\u21FF\u2600-\u27BF\u2B00-\u2BFF\u200D\uFE0F]")


def normalize(text):
    """Одинаковое оформление обеих версий, чтобы угадывали по голосу, а не по точкам и эмодзи."""
    text = EMOJI.sub("", text)
    text = re.sub(r"(?m)^\s*(?:[@#]\w+[\s,]*)+$", "", text)
    text = re.sub(r"Аппарат Елизаровой\s*$", "", text)
    text = re.sub(r"(?<=\w)–(?=\w)", "-", text)
    text = re.sub(r"[^\S\n]*—[^\S\n]*", " — ", text)
    paragraphs = []
    for p in filter(None, (re.sub(r"\s+", " ", p).strip() for p in text.split("\n"))):
        p = re.sub(r"(^|[.!?…]\s+)([а-яё])", lambda m: m.group(1) + m.group(2).upper(), p)
        paragraphs.append(p + "." if p[-1].isalnum() or p[-1] in "»)" else p)
    return "\n\n".join(paragraphs)


def load_originals():
    """Тексты по ключу из labels.json: номера постов сдвигаются при новой выгрузке."""
    texts = {hashlib.sha1(f"{p['date']}|{p['text']}".encode()).hexdigest()[:12]: p["text"]
             for p in json.loads((DATA / "posts.json").read_text(encoding="utf-8"))}
    return {l["i"]: texts[l["key"]]
            for l in json.loads((DATA / "labels.json").read_text(encoding="utf-8")) if l.get("тест")}


def fix(text, typos):
    """Опечатка в оригинале выдала бы Катю раньше голоса."""
    for wrong, right in typos.items():
        text = text.replace(wrong, right)
    return text


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("briefs")
    m = sub.add_parser("mix")
    m.add_argument("drafts", type=Path)
    m.add_argument("--out", type=Path, required=True)
    s = sub.add_parser("score")
    s.add_argument("key", type=Path)
    s.add_argument("answers", nargs="+", help="какой текст, по мнению читателя, написала Катя: 1A 2B")
    a = ap.parse_args()
    briefs = json.loads((DATA / "blind_test.json").read_text(encoding="utf-8"))

    if a.cmd == "briefs":
        for b in briefs:
            print(f"{b['i']}.txt | {b['формат']}, около {b['слов']} слов, {'с заголовком' if b['заголовок'] else 'без заголовка'} | {b['тема']}")
            print("".join(f"  - {t}\n" for t in b["тезисы"]))
    elif a.cmd == "mix":
        missing = [f"{b['i']}.txt" for b in briefs if not (a.drafts / f"{b['i']}.txt").is_file()]
        if missing:
            sys.exit(f"Нет текстов скилла: {', '.join(missing)}")
        originals = load_originals()
        random.shuffle(briefs)
        key, out = {}, ["# Где Катя?\n\nВ каждой паре один текст написала Катя. Отметьте, какой: A или B.\n"]
        for n, b in enumerate(briefs, 1):
            pair = [("Катя", fix(originals[b["i"]], b.get("опечатки", {}))),
                    ("скилл", (a.drafts / f"{b['i']}.txt").read_text(encoding="utf-8"))]
            random.shuffle(pair)
            key[str(n)] = "AB"[[who for who, _ in pair].index("Катя")]
            out.append(f"## {n}. {b['тема']}\n")
            out += [f"### {n}{letter}\n\n{normalize(text)}\n" for letter, (_, text) in zip("AB", pair)]
        a.out.mkdir(parents=True, exist_ok=True)
        (a.out / "test.md").write_text("\n".join(out), encoding="utf-8")
        (a.out / "key.json").write_text(json.dumps(key), encoding="utf-8")
        print(f"Читателю: {a.out / 'test.md'}\nКлюч, не показывать: {a.out / 'key.json'}")
    else:
        key = json.loads(a.key.read_text(encoding="utf-8"))
        answers = {x[:-1]: x[-1].upper().translate(str.maketrans("АВ", "AB")) for x in a.answers}
        if set(answers) != set(key) or set(answers.values()) - set("AB"):
            sys.exit(f"Нужен один ответ A или B на каждую пару: {', '.join(key)}")
        n, right = len(key), sum(answers[k] == key[k] for k in key)
        chance = sum(comb(n, k) for k in range(right, n + 1)) / 2 ** n
        print(f"Угадано {right} из {n}. Наугад столько или больше выходит в {chance:.0%} случаев.")
        print("Не угаданы пары:", ", ".join(k for k in key if answers[k] != key[k]) or "нет")


if __name__ == "__main__":
    main()
