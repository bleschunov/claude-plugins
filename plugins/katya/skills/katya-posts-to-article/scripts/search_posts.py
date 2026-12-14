"""Поиск по posts.json. Usage: python3 -I search_posts.py posts.json 'regex' [min_len]
Печатает индекс, дату, реакции, длину и начало поста. Полный текст: --show N [N ...]"""
import json, re, sys
P = json.load(open(sys.argv[1], encoding='utf-8'))
if sys.argv[2] == '--show':
    for i in map(int, sys.argv[3:]):
        p = P[i]; print(f"=== [{i}] {p['date']} r={p['reactions']}\n{p['text']}\n")
else:
    rx = re.compile(sys.argv[2], re.I); ml = int(sys.argv[3]) if len(sys.argv) > 3 else 300
    for i, p in enumerate(P):
        if len(p['text']) >= ml and rx.search(p['text']):
            print(f"[{i}] {p['date']} r={p['reactions']} len={len(p['text'])} | {p['text'][:140]!r}")
