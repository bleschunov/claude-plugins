"""Telegram HTML export (messages.html, можно несколько) -> posts.json.
Usage: python3 -I extract_posts.py messages.html [messages2.html ...] > posts.json"""
import re, html, json, sys
out = []
for path in sys.argv[1:]:
    t = open(path, encoding='utf-8').read()
    for m in re.split(r'<div class="message default', t)[1:]:
        d = re.search(r'title="(\d+ \w+ \d{4})', m)
        tx = re.search(r'<div class="text">(.*?)</div>', m, re.S)
        if not tx:
            continue
        s = re.sub(r'<br\s*/?>', '\n', tx.group(1))
        s = html.unescape(re.sub(r'<[^>]+>', '', s)).strip()
        r = sum(int(x) for x in re.findall(r'<span class="count">(\d+)</span>', m))
        out.append({"date": d.group(1) if d else "?", "reactions": r, "text": s})
json.dump(out, sys.stdout, ensure_ascii=False, indent=0)
