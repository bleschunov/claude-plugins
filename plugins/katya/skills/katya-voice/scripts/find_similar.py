"""Образцы голоса Кати из data/posts.json с разметкой data/labels.json.

  python3 -I find_similar.py genres                    жанры и число постов
  python3 -I find_similar.py etalon практика           полные тексты эталонов жанра
  python3 -I find_similar.py find 'подрост|родител'    похожие по теме [--genre Ж] [--n 6]
  python3 -I find_similar.py show 474 544              полные тексты по номеру

Отдаёт только посты со статусом «своё». Репосты, анонсы, «гладкие» тексты
и посты, отложенные для слепого теста, не показывает.

Источники мыслей для нового поста (плюс статусы «идея» и «гладкое», голосу по ним не учиться):

  python3 -I find_similar.py seed                      три случайных поста и близкие к ним
  python3 -I find_similar.py seed 'экзам|школ' --n 5   то же по теме
  python3 -I find_similar.py find 'стыд' --ideas       поиск и по источникам
  python3 -I find_similar.py show 49 564 --ideas       полные тексты источников
"""
import argparse
import hashlib
import json
import math
import random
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


def usable(p, ideas=False):
    allowed = ("своё", "идея", "гладкое") if ideas else ("своё",)
    return p["label"].get("статус") in allowed and not p["label"].get("тест")


def tag(p):
    status = p["label"]["статус"]
    genre = p["label"].get("жанр")
    return genre if status == "своё" else f"{genre or 'без жанра'}, только мысль"


def full(i, p):
    return f"=== [{i}] {p['date']} | {tag(p)}\n{p['text']}\n"


def line(i, p):
    return f"[{i}] {p['date']} | {tag(p)} | {len(p['text'])} зн. | {' '.join(p['text'].split())[:140]}"


def vectors(posts):
    """Веса слов поста. Первые пять букв вместо корня: для русских окончаний хватает."""
    words = {i: Counter(w[:5] for w in re.findall(r"[а-яё]{5,}", p["text"].lower())) for i, p in posts.items()}
    df = Counter(w for c in words.values() for w in c)
    out = {}
    for i, c in words.items():
        v = {w: (1 + math.log(n)) * math.log(len(posts) / df[w]) for w, n in c.items() if df[w] > 1}
        norm = math.sqrt(sum(x * x for x in v.values())) or 1
        out[i] = {w: x / norm for w, x in v.items()}
    return out


def related(i, vecs, n=4):
    score = {j: sum(x * v.get(w, 0) for w, x in vecs[i].items()) for j, v in vecs.items() if j != i}
    return sorted(score, key=score.get, reverse=True)[:n]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("genres")
    sub.add_parser("etalon").add_argument("genre")
    f = sub.add_parser("find")
    f.add_argument("regex")
    f.add_argument("--genre")
    f.add_argument("--n", type=int, default=6)
    f.add_argument("--ideas", action="store_true")
    sh = sub.add_parser("show")
    sh.add_argument("ids", type=int, nargs="+")
    sh.add_argument("--ideas", action="store_true")
    sd = sub.add_parser("seed")
    sd.add_argument("regex", nargs="?", default="")
    sd.add_argument("--n", type=int, default=3)
    a = ap.parse_args()

    posts = load()
    ideas = a.cmd == "seed" or getattr(a, "ideas", False)
    own = {i: p for i, p in posts.items() if usable(p, ideas)}
    genres = Counter(p["label"]["жанр"] for p in own.values() if "жанр" in p["label"])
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
            if hits and (not genre or p["label"].get("жанр") == genre):
                found.append((len(set(hits)), len(hits) / len(p["text"]), i))
        for _, _, i in sorted(found, reverse=True)[: a.n]:
            print(line(i, own[i]))
        if not found:
            print("Ничего не нашлось: взять корни слов пошире или эталоны жанра.")
    elif a.cmd == "seed":
        rx = re.compile(a.regex, re.I)
        pool = [i for i, p in own.items() if rx.search(p["text"])]
        if not pool:
            ap.exit(1, "По теме ничего нет: взять корни слов пошире.\n")
        vecs = vectors(own)
        for i in random.sample(pool, min(a.n, len(pool))):
            print(line(i, own[i]))
            print("".join(f"    рядом: {line(j, own[j])}\n" for j in related(i, vecs)))
    else:
        for i in a.ids:
            p = posts.get(i)
            if p and usable(p, ideas):
                print(full(i, p))
            else:
                l = p["label"] if p else {}
                why = "отложен для слепого теста" if l.get("тест") else l.get("статус", "нет разметки")
                print(f"=== [{i}] не образец голоса: {why}\n")


if __name__ == "__main__":
    main()
