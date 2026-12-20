"""Листы по планам, замер звука по планам, сквозная проверка готового файла."""
import re, numpy as np
from concurrent.futures import ThreadPoolExecutor
from PIL import Image
from core import *
from engine import lufs
from look import lay
def review(F, mode, ids):
    for p in F.work.glob('review/*.jpg'):
        if not ids or any(p.name.startswith(i) for i in ids): p.unlink()
    W, H = F.conf['size']; h = 144 if W > H else 300; w = ev(h*W/H)
    for ch in F.edit()['chapters']:
        if ids and ch['id'] not in ids: continue
        raw = ff('-i', F.work/mode/f"{ch['id']}_v.mp4", '-vf', f'scale={w}:{h}', '-pix_fmt', 'rgb24', '-f', 'rawvideo', '-'); n = len(raw)//(w*h*3); at = 0; cells = []
        if n != ch['frames']: print(f"ВНИМАНИЕ {ch['id']}: кадров {n}, в плане {ch['frames']}")
        for s in [s for g in ch['segments'] for s in g['shots']]:
            for j, k in enumerate([1, s['n']//2, s['n']-2] if s['n'] <= 150 else [1, s['n']//5, 2*s['n']//5, 3*s['n']//5, 4*s['n']//5, s['n']-2]):
                i = min(at+k, n-1)*w*h*3; cells.append((('#%d ' % s['src'][0]['c'] if j == 0 else '')+f'{(at+k)/FPS:.1f}', Image.frombytes('RGB', (w, h), raw[i:i+w*h*3])))
            at += s['n']
        lay(cells, F.work/'review', ch['id'], h, 9, (w+2)*(6 if W > H else 11))
def level(x):
    db = 20*np.log10(np.sqrt((x**2).mean())+1e-9) if len(x) else -99; return lufs(x) if len(x) > .5*SR and db > -60 else db
def audit(F, mode):
    for c in F.edit()['chapters']:
        v, m = np.load(F.work/mode/f"audio/{c['id']}_stems.npy").astype(float); at = 0; row = []
        for s in [s for g in c['segments'] for s in g['shots']]:
            a, b = at*SR//FPS, (at+s['n'])*SR//FPS; r = level(v[a:b]+m[a:b]); row.append(f"{at/FPS:.0f}с#{s['src'][0]['c']}{s['a'][0]} клип{level(v[a:b]):.0f} муз{level(m[a:b]):.0f}"+(' !!' if r < -24 or r > -11 else '')); at += s['n']
        x = (v+m)[:at*SR//FPS]; k = SR//2; w = x[:len(x)//k*k].reshape(-1, k, 2); e = 10*np.log10((w**2).mean((1, 2))+1e-12); print(f"== {c['id']} {lufs(x):.1f} LUFS; тише -42 дБ (с): {[float(i/2) for i in np.flatnonzero(e < -42)][:12]}"); print('  ', '; '.join(row))
def verify(F, f=None):
    f = Path(f) if f else F.root/'film.mp4'; E = F.edit(); full = sum(c['frames'] for c in E['chapters']); bad = []
    def info(*a): return subprocess.run(['ffmpeg', '-nostdin', '-hide_banner', '-i', str(f), *a, '-f', 'null', '-'], capture_output=True, text=True, errors='replace').stderr
    with ThreadPoolExecutor(3) as ex:
        v = ex.submit(info, '-map', '0:v:0', '-vf', 'scale=480:-2,blackdetect=d=0.1:pix_th=0.06:pic_th=0.98,freezedetect=n=0.0008:d=0.7'); a = ex.submit(info, '-vn', '-af', 'ebur128=peak=true:framelog=quiet'); r = ex.submit(ff, '-i', f, '-vn', '-f', 'f32le', '-ar', SR, '-ac', '2', '-')
        j = json.loads(run(['ffprobe', '-v', 'error', '-count_packets', '-show_streams', '-show_format', '-of', 'json', f])); V = next(s for s in j['streams'] if s['codec_type'] == 'video'); t, au = v.result(), a.result(); x = np.frombuffer(r.result(), '<f4').reshape(-1, 2).astype(float)
    print(f"{f}\n{full/FPS/60:.2f} мин, {V['width']}x{V['height']}, {V['codec_name']}, {V['color_space']}/{V['color_range']}, {int(j['format']['size'])/1e6:.0f} МБ")
    I = float(re.findall(r'I:\s+(-?[\d.]+) LUFS', au)[-1]); P = float(re.findall(r'Peak:\s+(-?[\d.]+) dBFS', au)[-1]); print(f'громкость {I} LUFS, пик {P} dBTP')
    if int(V['nb_read_packets']) != full: bad.append(f"кадров {V['nb_read_packets']}, в плане {full}")
    if abs(I+14) > 1: bad.append('громкость не -14 LUFS')
    if P > -.5 or (np.abs(x) >= .999).any(): bad.append('перегруз')
    for s, e in re.findall(r'black_start:([\d.]+) black_end:([\d.]+)', t):
        if float(s) > 1 and float(e) < full/FPS-1: bad.append(f'чёрное {s}-{e} с')
    bad += [f'застывший кадр с {s} с' for s in re.findall(r'freeze_start: ([\d.]+)', t)]
    k = SR//2; w = x[:len(x)//k*k].reshape(-1, k, 2); e = 10*np.log10((w**2).mean((1, 2))+1e-12); q = [float(i/2) for i in np.flatnonzero(e < -45) if 1 < i/2 < full/FPS-1]
    if q: bad.append(f'тишина на {q[:10]} с')
    d = np.abs(np.diff(x.mean(1))); at = 0; titles = []
    for c in E['chapters']:
        for s in [s for g in c['segments'] for s in g['shots']]:
            i = at*SR//FPS
            if 4000 < i < len(d)-4000 and d[i-40:i+40].max() > max(.08, 3*np.percentile(d[i-4000:i+4000], 99.9)): bad.append(f'щелчок на склейке {at/FPS:.2f} с')
            if s.get('title'): titles.append((at/FPS, s['title']))
            at += s['n']
    print('таймкоды:'); [print(f'  {int(t//60)}:{int(t%60):02d} {n}') for t, n in titles]
    print('\n'.join('ВНИМАНИЕ '+b for b in bad) or 'OK'); return not bad
