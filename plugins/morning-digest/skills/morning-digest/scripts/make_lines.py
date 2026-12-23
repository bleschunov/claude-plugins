# make_lines.py script.txt lines.tsv
# Из сценария делает таблицу реплик для render_libra.py: по строке на реплику F/M.
# Проверяет формат и печатает число реплик и слов, чтобы прикинуть длину выпуска.
import sys, re, csv

src, dst = sys.argv[1:3]
MODE = {"!": "живее", "~": "перебивает", "": ""}
rows, chapter, words, bad = [], "", 0, []
for n, raw in enumerate(open(src, encoding="utf-8"), 1):
    line = raw.strip()
    if not line:
        continue
    if line.startswith("#"):
        chapter = line[1:].strip()
        continue
    m = re.match(r"([FM])([!~]?):\s*(.+)", line)
    if not m:
        bad.append(f"строка {n}: {line[:60]}")
        continue
    w, f, text = m.groups()
    num = len(rows) + 1
    plain = text.replace("\u0301", "")
    words += len(plain.split())
    rows.append({"file": f"{num:03d}_{w}.wav", "voice": "Ира" if w == "F" else "Денис",
                 "mode": MODE[f], "chapter": chapter, "text": text, "text_no_stress": plain})
if bad:
    sys.exit("Не по формату сценария:\n" + "\n".join(bad))
if not rows or not open(src, encoding="utf-8").readline().startswith("#"):
    sys.exit("Сценарий должен начинаться с главы: строки «# Название»")
with open(dst, "w", encoding="utf-8", newline="") as fh:
    wr = csv.DictWriter(fh, fieldnames=list(rows[0]), delimiter="\t", lineterminator="\n")
    wr.writeheader()
    wr.writerows(rows)
print(f"{len(rows)} реплик, {words} слов: выпуск ≈{words/140+2.2:.0f} мин (цель 15–20)")
