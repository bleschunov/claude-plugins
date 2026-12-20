# /// script
# requires-python = ">=3.10,<3.14"
# dependencies = ["openai-whisper", "numpy"]
# ///
"""Расшифровка с таймкодами слов, локально: uv run transcribe.py ПРОЕКТ [--lang ru] [--model turbo] [--clips 1,5]  -> work/speech.json
Первый запуск скачивает whisper и модель (~1.6 ГБ для turbo)."""
import argparse, json, sys, wave
from pathlib import Path
import numpy as np, torch, whisper, whisper.timing as T
a = argparse.ArgumentParser(); a.add_argument('project'); a.add_argument('--lang'); a.add_argument('--model', default='turbo'); a.add_argument('--clips'); a = a.parse_args()
R = Path(a.project); conf = json.loads((R/'project.json').read_text()) if (R/'project.json').exists() else {}
if torch.backends.mps.is_available(): dev = 'mps'; dtw = T.dtw_cpu; T.dtw = lambda x: dtw(x.cpu().double().numpy())   # float64 на MPS нет
else: dev = 'cuda' if torch.cuda.is_available() else 'cpu'
m = whisper.load_model(a.model, device=dev); f = R/'work/speech.json'; out = json.loads(f.read_text()) if f.exists() else {}
for n in [int(x) for x in a.clips.split(',')] if a.clips else [c['n'] for c in json.loads((R/'clips.json').read_text())]:
    p = R/f'work/wav/{n:04d}.wav'
    if n in conf.get('exclude', []) or not p.exists() or (str(n) in out and not a.clips): continue
    w = wave.open(str(p)); x = np.frombuffer(w.readframes(w.getnframes()), '<i2').reshape(-1, 2).mean(1)/32768; x = x[:len(x)//3*3].reshape(-1, 3).mean(1).astype('f4')
    if len(x) < 8000 or np.abs(x).max() < .003: continue
    r = m.transcribe(x, language=a.lang or conf.get('lang', 'ru'), fp16=dev == 'cuda', word_timestamps=True, condition_on_previous_text=False, temperature=0.)
    out[str(n)] = [[round(float(q['start']), 2), round(float(q['end']), 2), q['word'].strip()] for s in r['segments'] for q in s.get('words', [])]
    line, last = [], None
    for s, e, q in out[str(n)]:
        if last is None or s-last > .35: line.append(f'[{s:.1f}]')
        line.append(q); last = e
    print(n, *line, f'<{last:.1f}>' if last else '(речи нет)', flush=True); f.write_text(json.dumps(out, ensure_ascii=False))
