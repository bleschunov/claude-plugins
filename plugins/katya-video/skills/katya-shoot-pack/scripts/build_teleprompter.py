#!/usr/bin/env python3
"""Собирает страницу телесуфлёра из дублей.

    python3 -I build_teleprompter.py дубли.json --title "Название" --out суфлёр.html
"""
import argparse
import hashlib
import html
import json
import re
import sys
from pathlib import Path

WORDS_PER_MINUTE = 130
LONG_TAKE = 110
TEMPLATE = Path(__file__).resolve().parent.parent / "assets" / "teleprompter.html"


def check(data):
    if not isinstance(data, list) or not data:
        sys.exit("Нужен непустой список блоков.")
    for n, b in enumerate(data, 1):
        if not isinstance(b, dict) or not isinstance(b.get("t"), str):
            sys.exit(f"Блок {n}: нет названия «t».")
        c = b.get("c", [])
        if not isinstance(c, list) or not all(isinstance(x, str) and x.strip() for x in c):
            sys.exit(f"Блок {n}: «c» должен быть списком непустых строк.")
        if bool(b.get("ins")) == bool(c):
            sys.exit(f"Блок {n}: нужны либо дубли в «c», либо «ins»: true без дублей.")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("takes")
    p.add_argument("--title", required=True)
    p.add_argument("--out", required=True)
    a = p.parse_args()

    data = json.loads(Path(a.takes).read_text(encoding="utf-8"))
    check(data)
    # «<» экранируется, чтобы текст не мог закрыть тег script
    payload = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    values = {
        "TITLE": html.escape(a.title),
        "KEY": "tp-" + hashlib.sha1(a.title.encode()).hexdigest()[:10],
        "DATA": payload,
    }
    page = re.sub(r"__(TITLE|KEY|DATA)__", lambda m: values[m[1]], TEMPLATE.read_text(encoding="utf-8"))
    Path(a.out).write_text(page, encoding="utf-8")

    takes = [(f"{i}.{j}", len(re.findall(r"\w+(?:-\w+)*", t)))
             for i, b in enumerate(data, 1) for j, t in enumerate(b.get("c", []), 1)]
    words = sum(w for _, w in takes)
    print(f"Дублей: {len(takes)}, слов: {words}, примерно {words / WORDS_PER_MINUTE:.1f} мин без вставок")
    long = [f"{n} ({w})" for n, w in takes if w > LONG_TAKE]
    if long:
        print("Длинные дубли, слов:", ", ".join(long))


if __name__ == "__main__":
    main()
