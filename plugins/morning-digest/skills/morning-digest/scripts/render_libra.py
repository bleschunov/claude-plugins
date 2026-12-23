# render_libra.py lines.tsv OUT_DIR [--stress] [--only 1,2,3] [--seed N]
# Ира -> nina, Денис -> jon; "живее" -> style excited.
import sys, os, csv, argparse
from libra_tts import LibraTTS
ap = argparse.ArgumentParser()
ap.add_argument("tsv"); ap.add_argument("out")
ap.add_argument("--stress", action="store_true", help="использовать колонку text (с U+0301)")
ap.add_argument("--only", default="")
ap.add_argument("--seed", type=int, default=0)
ap.add_argument("--female", default="nina"); ap.add_argument("--male", default="jon")
ap.add_argument("--force", action="store_true")
a = ap.parse_args()
os.makedirs(a.out, exist_ok=True)
rows = list(csv.DictReader(open(a.tsv, encoding="utf-8"), delimiter="\t"))
only = {int(x) for x in a.only.split(",") if x}
tts = LibraTTS()
for i, r in enumerate(rows, 1):
    if only and i not in only: continue
    path = os.path.join(a.out, r["file"])
    if os.path.exists(path) and not a.force: continue
    voice = a.female if r["file"].endswith("_F.wav") else a.male
    style = "excited" if r["mode"] == "живее" else None
    text = r["text"] if a.stress else r["text_no_stress"]
    audio = tts.synthesize(text, voice=voice, lang="ru", style=style, seed=a.seed + i, gap=0.25)
    tts.save(path, audio)
    print(f"{r['file']} {len(audio)/tts.sample_rate:.1f}s", flush=True)
