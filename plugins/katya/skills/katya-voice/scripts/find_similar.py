"""Образцы голоса Кати из data/posts.json с разметкой data/labels.json.

  python3 -I find_similar.py genres                    жанры и число постов
  python3 -I find_similar.py etalon практика           полные тексты эталонов жанра
  python3 -I find_similar.py find 'подрост|родител'    похожие по теме [--genre Ж] [--n 6]
  python3 -I find_similar.py show 474 544              полные тексты по номеру

Отдаёт только посты со статусом «своё». Репосты, анонсы, «гладкие» тексты
и посты, отложенные для слепого теста, не показывает.
"""
import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"


def load():
    """Размеченные посты. Разметка привязана к тексту, поэтому переживает новую выгрузку."""
    posts = json.loads((DATA / "posts.json").read_text(encoding="utf-8"))
    labels = {l["key"]: l for l in json.loads((DATA / "labels.json").read_text(encoding="utf-8"))}
    out = {}
    for i, p in enumerate(posts):
        key = hashlib.sha1(f"{p['date']}|{p['text']}".encode()).hexdigest()[:12]
        out[i] = {**p, "label": labels.get(key, {})}
    return out


def usable(p):
    return p["label"].get("статус") == "своё" and not p["label"].get("тест")


def full(i, p):
    return f"=== [{i}] {p['date']} | {p['label']['жанр']}\n{p['text']}\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("genres")
    sub.add_parser("etalon").add_argument("genre")
    f = sub.add_parser("find")
    f.add_argument("regex")
    f.add_argument("--genre")
    f.add_argument("--n", type=int, default=6)
    sub.add_parser("show").add_argument("ids", type=int, nargs="+")
    a = ap.parse_args()

    posts = load()
    own = {i: p for i, p in posts.items() if usable(p)}
    genres = Counter(p["label"]["жанр"] for p in own.values())
    genre = getattr(a, "genre", None)
    if genre and genre not in genres:
        ap.error(f"нет жанра «{genre}». Есть: {', '.join(genres)}")

    if a.cmd == "genres":
        for g, n in genres.most_common():
            e = [i for i, p in own.items() if p["label"]["жанр"] == g and p["label"].get("эталон")]
            print(f"{g}: {n}, эталоны {e}")
    elif a.cmd == "etalon":
        for i, p in own.items():
            if p["label"]["жанр"] == genre and p["label"].get("эталон"):
                print(full(i, p))
    elif a.cmd == "find":
        # Сначала посты, где встретилось больше разных слов запроса, потом где они чаще.
        rx = re.compile(a.regex, re.I)
        found = []
        for i, p in own.items():
            hits = [m.group(0).lower() for m in rx.finditer(p["text"])]
            if hits and (not genre or p["label"]["жанр"] == genre):
                found.append((len(set(hits)), len(hits) / len(p["text"]), i))
        for _, _, i in sorted(found, reverse=True)[: a.n]:
            p = own[i]
            print(f"[{i}] {p['date']} | {p['label']['жанр']} | {len(p['text'])} зн. | {' '.join(p['text'].split())[:140]}")
        if not found:
            print("Ничего не нашлось: взять корни слов пошире или эталоны жанра.")
    else:
        for i in a.ids:
            p = posts.get(i)
            if p and usable(p):
                print(full(i, p))
            else:
                l = p["label"] if p else {}
                why = "отложен для слепого теста" if l.get("тест") else l.get("статус", "нет разметки")
                print(f"=== [{i}] не образец голоса: {why}\n")


if __name__ == "__main__":
    main()
