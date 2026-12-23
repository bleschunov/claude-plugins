"""Индекс, прокси, контактные листы, громкость по секундам."""
import re, wave, numpy as np
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from PIL import Image, ImageDraw
from core import *
EXT = {'.mov', '.mp4', '.m4v', '.avi', '.mkv', '.mts', '.m2ts', '.webm', '.3gp'}
def probe(p):
    j = json.loads(run(['ffprobe', '-v', 'error', '-show_streams', '-show_format', '-of', 'json', p])); v = next((s for s in j['streams'] if s['codec_type'] == 'video' and not s.get('disposition', {}).get('attached_pic')), None)
    if not v or float(j['format'].get('duration', 0)) < .3: return None
    tags = {k.lower(): x for s in (v, j['format']) for k, x in s.get('tags', {}).items()}; rot = next((int(d['rotation']) for d in v.get('side_data_list', []) if 'rotation' in d), 0)
    w, h = (v['height'], v['width']) if rot % 180 else (v['width'], v['height']); t = tags.get('com.apple.quicktime.creationdate') or tags.get('creation_time'); sure = bool(t)
    t = re.sub(r'([+-]\d\d)(\d\d)$', r'\1:\2', t).replace('Z', '+00:00') if t else datetime.fromtimestamp(os.path.getmtime(p)).astimezone().isoformat()
    g = re.match(r'([+-][\d.]+)([+-][\d.]+)', tags.get('com.apple.quicktime.location.iso6709') or tags.get('location') or '')
    return dict(path=str(p), time=t, sure=sure, duration=round(min(float(v.get('duration') or 1e9), float(j['format']['duration'])), 3), width=w, height=h,
                audio=any(s['codec_type'] == 'audio' for s in j['streams']), hdr=v.get('color_transfer') in ('arib-std-b67', 'smpte2084'), gps=[float(g[1]), float(g[2])] if g else None)
def index(src, out, recursive=False):
    """Номера постоянные: повторный запуск дописывает новые файлы в конец."""
    out = Path(out).resolve(); out.mkdir(parents=True, exist_ok=True); f = out/'clips.json'; old = json.loads(f.read_text()) if f.exists() else []; known = {c['path'] for c in old}; files = []
    for s in map(Path, src):
        if not s.exists(): die(f'нет {s}')
        files += [s] if s.is_file() else [p for p in (s.rglob('*') if recursive else s.glob('*'))]
    files = sorted({p.resolve() for p in files if p.suffix.lower() in EXT and not p.name.startswith('.') and out not in p.resolve().parents} - {Path(k) for k in known}); bad = []
    def one(p):
        try: return probe(p)
        except Exception as e: bad.append(f'{p.name}: {str(e)[-120:]}')
    with ThreadPoolExecutor(6) as ex: new = [c for c in ex.map(one, files) if c]
    key = lambda c: datetime.fromisoformat(c['time']).timestamp(); n0 = max([c['n'] for c in old], default=0)
    new = [dict(n=n0+i+1, **c) for i, c in enumerate(sorted(new, key=key))]; f.write_text(json.dumps(old+new, ensure_ascii=False, indent=0))
    for c in old+new: print(c['n'], ('' if c['sure'] else '~')+c['time'][:16], f"{c['duration']:.0f}с", 'верт' if c['height'] > c['width'] else 'гор', 'HDR' if c['hdr'] else '', c['gps'] or 'без GPS', Path(c['path']).name)
    a = old+new; print(f"всего {len(a)} клипов, {sum(c['duration'] for c in a)/60:.1f} мин, вертикальных {sum(c['height'] > c['width'] for c in a)}"); [print('НЕ ПРОЧИТАН', b) for b in bad]
def proxies(F):
    def one(n):
        c = F.clips[n]; p, w = F.proxy(n), F.wav(n)
        if not Path(c['path']).exists(): die(f"нет файла {c['path']} - подключи диск")
        if not w.exists():
            t = w.with_suffix('.t.wav'); ff(*(['-i', c['path'], '-map', '0:a:0'] if c['audio'] else ['-f', 'lavfi', '-i', f'anullsrc=r={SR}:cl=stereo', '-t', c['duration']]), '-ac', '2', '-ar', SR, '-c:a', 'pcm_s16le', t); t.rename(w)
        if not p.exists():
            t = p.with_suffix('.t.mp4'); vf = f"fps={FPS},{to709(c)}scale='if(gt(iw,ih),960,-2)':'if(gt(iw,ih),-2,960)':out_color_matrix=bt709:out_range=tv,format=yuv420p"
            enc = ['-c:v', 'h264_videotoolbox', '-b:v', '2500k'] if MAC else ['-c:v', 'libx264', '-preset', 'veryfast', '-crf', '24']
            ff(*(['-hwaccel', 'videotoolbox'] if MAC else []), '-i', c['path'], '-map', '0:v:0', '-vf', vf, '-an', *enc, '-g', '15', t); t.rename(p)
    with ThreadPoolExecutor(4) as ex: list(ex.map(one, F.use()))
    print('прокси готовы:', len(F.use()))
def lay(cells, out, name, H, rows=6, WD=1900):
    """cells: [(подпись, картинка)] -> листы по rows рядов"""
    ft = font(17); R, x = [[]], 0
    for s, im in cells:
        if x+im.width > WD: R.append([]); x = 0
        R[-1].append((x, im, s)); x += im.width+2
    for k in range(0, len(R), rows):
        im = Image.new('RGB', (WD, H*len(R[k:k+rows]))); d = ImageDraw.Draw(im)
        for y, r in enumerate(R[k:k+rows]):
            for x, f, s in r: im.paste(f, (x, y*H)); d.rectangle((x, y*H, x+d.textlength(s, ft)+6, y*H+21), fill='black'); d.text((x+3, y*H), s, font=ft, fill='yellow')
        p = out/f'{name}_{k//rows:02d}.jpg'; im.save(p, quality=85); print(p)
def grab(F, n, t, H):
    p = F.work/f'cache/f{n:04d}_{t:.2f}_{H}.png'
    if not p.exists(): ff('-ss', f'{t:.2f}', '-i', F.proxy(n), '-frames:v', '1', '-vf', f'scale=-2:{H}', p)
    return Image.open(p).convert('RGB') if p.exists() else None
def sheet(F, jobs, name, H):
    with ThreadPoolExecutor(6) as ex: ims = list(ex.map(lambda j: grab(F, *j, H), jobs))
    lay([(f'{n} {t:.1f}', im) for (n, t), im in zip(jobs, ims) if im], F.work/'sheets', name, H)
def sheets(F):
    """Обзор: кадр каждые ~2 с, короткие клипы - 2-3 кадра"""
    J = []
    for n in F.use(): d = F.clips[n]['duration']; k = max(2 if d < 1.5 else 3, round(d/2)); J += [(n, d*(i+.5)/k) for i in range(k)]
    sheet(F, J, 's', 230)
def dense(F, name, step, specs):
    """specs: «12» или «12:3-9.5» - кадры с шагом step"""
    J = []
    for a in specs:
        n, _, r = a.partition(':'); c = F.clip(int(n)); s, e = map(float, r.split('-')) if r else (0, c['duration']); t = s
        while t <= min(e, c['duration']-.1): J.append((c['n'], t)); t += step
    sheet(F, J, 'd_'+name, 190)
def loud(F):
    """дБ по секундам и доля НЧ: высокая доля - ветер или гул"""
    for n in F.use():
        w = wave.open(str(F.wav(n))); x = np.frombuffer(w.readframes(w.getnframes()), '<i2').reshape(-1, 2).mean(1)/32768; s = np.abs(np.fft.rfft(x))**2; f = np.fft.rfftfreq(len(x), 1/SR)
        print(n, f'НЧ {s[f < 150].sum()/(s.sum()+1e-12):.2f}', *[round(float(20*np.log10(np.sqrt(np.mean(x[k:k+SR]**2))+1e-6))) for k in range(0, max(1, len(x)-SR//4), SR)])
def exclude(F, nums):
    """Личное: клип больше не берётся никуда, все производные файлы удаляются. Оригинал не трогается."""
    F.conf['exclude'] = sorted(F.exclude | set(nums)); F.save_conf()
    for n in nums:
        for p in [F.proxy(n), F.wav(n), *F.work.glob(f'cache/f{n:04d}_*')]: p.unlink(missing_ok=True)
    for p in [*F.work.glob('sheets/*.jpg'), *F.work.glob('review/*.jpg'), *F.work.glob('*/shots/*.mp4'), *F.work.glob('*/*_v.mp4'), *F.work.glob('cache/a_*')]: p.unlink()
    sp = F.work/'speech.json'
    if sp.exists(): sp.write_text(json.dumps({k: v for k, v in json.loads(sp.read_text()).items() if int(k) not in nums}, ensure_ascii=False))
    print('исключены:', F.conf['exclude'], '- листы и отрендеренные планы удалены, собери заново')
