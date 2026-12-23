"""Проверка счётных правил b17 для статьи.

  python3 -I check.py статья.html     разметка редактора b17 (h2, blockquote, hr.class_cut)
  python3 -I check.py статья.txt      простой текст: цитата начинается с «> », реклама после строки ---

Код выхода 1, если есть нарушение.
"""
import re
import sys
from html.parser import HTMLParser

MIN_TEXT, MAX_AD, MAX_QUOTES, MAX_LINKS = 2000, 250, 0.30, 2
BLOCKS = {"p", "h1", "h2", "h3", "li", "blockquote", "div", "br"}
URL = re.compile(r"(?:https?://|www\.|t\.me/)\S+")
EMOJI = re.compile(r"[\U0001F000-\U0001FAFF\u2600-\u27BF]")
CAPS = re.compile(r"\b[А-ЯЁ]{4,}(?:\s+[А-ЯЁ]{2,})+\b")


class Article(HTMLParser):
    def __init__(self):
        super().__init__()
        self.text, self.quote, self.ad = [], [], []
        self.depth, self.cut, self.link, self.links = 0, False, False, 0

    def bucket(self):
        return self.ad if self.cut else self.quote if self.depth else self.text

    def handle_starttag(self, tag, attrs):
        if tag == "hr" and "class_cut" in (dict(attrs).get("class") or ""):
            self.cut = True
        if tag == "blockquote":
            self.depth += 1
        if tag == "a" and not self.cut:
            self.link, self.links = True, self.links + 1

    def handle_endtag(self, tag):
        if tag == "blockquote":
            self.depth = max(0, self.depth - 1)
        if tag == "a":
            self.link = False
        if tag in BLOCKS:
            self.bucket().append("\n")

    def handle_data(self, data):
        if not self.link:
            self.bucket().append(data)


def parse(raw):
    if re.search(r"<(p|h2|blockquote)\b", raw):
        a = Article()
        a.feed(raw)
        a.close()
        return "".join(a.text), "".join(a.quote), "".join(a.ad), a.links
    body, _, ad = re.sub(r"\r", "", raw).partition("\n---\n")
    lines = body.split("\n")
    text = "\n".join(x for x in lines if not x.startswith("> "))
    return text, "\n".join(x[2:] for x in lines if x.startswith("> ")), ad, 0


def size(s):
    return len(re.sub(r"\s+", " ", s).strip())


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    text, quote, ad, links = parse(open(sys.argv[1], encoding="utf-8").read())
    links += len(URL.findall(text))
    n, q, a = size(URL.sub("", text)), size(quote), size(ad)
    share = q / (n + q) if n + q else 0
    rows = [
        (n >= MIN_TEXT, f"текст без цитат, ссылок и рекламы: {n} зн. (минимум {MIN_TEXT})"),
        (share <= MAX_QUOTES, f"цитаты: {share:.0%} (максимум {MAX_QUOTES:.0%})"),
        (a <= MAX_AD, f"под линией: {a} зн. (максимум {MAX_AD})"),
        (links <= MAX_LINKS, f"ссылок в тексте: {links} (максимум {MAX_LINKS}, только справочные)"),
        (not EMOJI.search(text), "без смайлов"),
        (not CAPS.search(text), "без капса"),
    ]
    for ok, line in rows:
        print("ок       " if ok else "НАРУШЕНИЕ", line)
    sys.exit(0 if all(ok for ok, _ in rows) else 1)


if __name__ == "__main__":
    main()
