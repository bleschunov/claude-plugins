"""Рендер edit.json. Каждый план кодируется один раз из оригинала и кэшируется по своим параметрам, звук сводится в numpy."""
import hashlib, wave, numpy as np
from concurrent.futures import ThreadPoolExecutor
from core import *
import engine, themes
from engine import lufs, limit, band
SPF = SR//FPS; PAD = .08; TAIL = 5*SR; HERE = Path(__file__).parent
def md(x): return hashlib.md5(json.dumps(x, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]
def joined(a, b):
    """соседние планы одного клипа встык: звук идёт неразрывно, меняется только кадрировка"""
    return a['a'] != 'mute' and b['a'] == a['a'] and len(a['src']) == len(b['src']) == 1 and a['src'][0]['c'] == b['src'][0]['c'] and abs(a['src'][0]['t']+a['n']/FPS*a.get('sp', 1)-b['src'][0]['t']) < .02 and all(a.get(k) == b.get(k) for k in ('g', 'hp', 'sp'))
def ramp(v, n, t):
    k = np.hanning(int(t*SR/100)*2+1); k /= k.sum(); return np.interp(np.arange(n), np.arange(len(v))*100, np.convolve(np.pad(v, len(k)//2, mode='edge'), k, 'valid'))
class Render:
    def __init__(s, F, mode):
        s.F, s.final = F, mode == 'final'; W, H = F.conf['size']; s.W, s.H = (W, H) if s.final else (ev(W/3), ev(H/3)); s.out = F.work/mode; s.mode = mode
        for d in ('shots', 'audio'): (s.out/d).mkdir(parents=True, exist_ok=True)
        s.code = hashlib.md5(b''.join((HERE/f).read_bytes() for f in ('engine.py', 'themes.py'))).hexdigest()
    def title(s, text):
        W, H = s.F.conf['size']; p = s.out/f"title_{md([text, W, H, s.F.conf.get('font'), 2])}.png"
        if p.exists(): return p
        from PIL import Image, ImageDraw, ImageFilter
        t = text.upper(); z = int(min(W, H)*.16); tr = z*.06
        while True:
            f = font(z, t, s.F.conf.get('font')); w = sum(f.getlength(c)+tr for c in t)-tr
            if w < W*.9: break
            z = int(z*.93)
        im = Image.new('RGBA', (W, H)); sh = Image.new('L', im.size); ds, di = ImageDraw.Draw(sh), ImageDraw.Draw(im); x = (W-w)/2
        for c in t: ds.text((x, H*.71), c, font=f, fill=255); di.text((x, H*.71), c, font=f, fill='white'); x += f.getlength(c)+tr
        a = sh.filter(ImageFilter.GaussianBlur(H/49)).point(lambda v: int(min(255, v*1.5)*.62)); z0 = Image.new('L', im.size); q = p.with_suffix('.t.png')
        Image.alpha_composite(Image.merge('RGBA', (z0, z0, z0, a)), im).resize((s.W, s.H), Image.LANCZOS).save(q); q.rename(p); return p
    def crop(s, w, h, ar, x):
        cw, ch = (w, w/ar) if w/h < ar else (h*ar, h); z = x.get('z', 1); cw, ch = min(w, ev(cw/z)), min(h, ev(ch/z)); return f"crop={cw}:{ch}:{int((w-cw)*x.get('fx', .5))//2*2}:{int((h-ch)*x.get('fy', .4))//2*2}"
    def video(s, sh):
        out = s.out/f"shots/{md([{k: sh.get(k) for k in ('src', 'n', 'lay', 'sp', 'title', 'fin', 'fout', 'tdel')}, s.W, s.H, s.F.conf.get('font'), 1])}.mp4"
        if out.exists(): return out
        sp = sh.get('sp', 1.); dur = sh['n']/FPS; N = len(sh['src']); gap = max(2, s.W//480); inp, fc, cells = [], [], []; tall = s.H > s.W
        for i, x in enumerate(sh['src']):
            c = s.F.clip(x['c']); w, h = c['width'], c['height']
            if not s.final: w, h = (960, ev(960*h/w)) if w > h else (ev(960*w/h), 960)
            inp += (['-hwaccel', 'videotoolbox'] if s.final and MAC else [])+['-ss', f"{x['t']:.3f}", '-t', f'{dur*sp+.4:.3f}', '-i', c['path'] if s.final else s.F.proxy(x['c'])]
            pre = f'[{i}:v:0]setpts=(PTS-STARTPTS)/{sp},fps={FPS}:start_time=0,'+(to709(c) if s.final else '')+(f"transpose={x['rot']}," if x.get('rot') else '')
            if x.get('rot'): w, h = h, w
            if sh['lay'] == 'blur':
                fw, fh = (ev(s.H*w/h), s.H) if w/h < s.W/s.H else (s.W, ev(s.W*h/w)); k = s.W/1920
                fc.append(f"{pre}split[a][b];[a]{s.crop(w, h, s.W/s.H, {})},zscale={ev(s.W/4)}:{ev(s.H/4)}:{CS},format=yuv420p,gblur=sigma={max(3, 14*k):.1f},scale={s.W}:{s.H}:flags=bicubic,eq=brightness=-0.07:saturation=0.85[bg];[b]zscale={fw}:{fh}:filter=lanczos:{CS},format=yuv420p[fg];[bg][fg]overlay={int((s.W-fw)*x.get('px', sh.get('px', .5)))//2*2}:{(s.H-fh)//4*2}[v]")
            else:
                W, H = (s.W, ev((s.H-gap*(N-1))/N)) if tall else (ev((s.W-gap*(N-1))/N), s.H)
                if N == 1: W, H = s.W, s.H
                fc.append(f"{pre}{s.crop(w, h, W/H, x)},zscale={W}:{H}:filter=lanczos:{CS},format=yuv420p,setsar=1[c{i}]")
        if sh['lay'] != 'blur':
            if N == 1: fc.append('[c0]null[v]')
            else: fc.append(''.join(f"[c{j}]pad={'iw:ih+' if tall else 'iw+'}{gap if j < N-1 else 0}{'' if tall else ':ih'}:0:0:black[p{j}];" for j in range(N))+''.join(f'[p{j}]' for j in range(N))+f"{'v' if tall else 'h'}stack={N},scale={s.W}:{s.H}[v]")
        last = 'v'
        if sh.get('title'):
            td = sh.get('tdel', .25); tl = min(2.9, dur-td-.15); inp += ['-loop', '1', '-framerate', FPS, '-t', f'{dur:.3f}', '-i', s.title(sh['title'])]
            fc.append(f'[{N}:v]format=rgba,fade=in:st={td}:d=0.25:alpha=1,fade=out:st={td+tl-.35:.3f}:d=0.35:alpha=1[t];[v][t]overlay=0:0:format=auto[vt]'); last = 'vt'
        fade = (f",fade=in:st=0:d={sh['fin']:.3f}" if sh.get('fin') else '')+(f",fade=out:st={dur-sh['fout']:.3f}:d={sh['fout']:.3f}" if sh.get('fout') else '')
        fc.append(f'[{last}]tpad=stop_mode=clone:stop_duration=0.2{fade},format=yuv420p[o]'); t = out.with_suffix('.t.mp4')
        ff(*inp, '-filter_complex', ';'.join(fc), '-map', '[o]', '-an', '-frames:v', sh['n'], '-r', FPS, '-c:v', 'libx264', '-preset', 'medium' if s.final else 'ultrafast', '-crf', 17 if s.final else 27, '-profile:v', 'high', '-threads', 5 if s.final else 2, '-g', 60, '-bf', 2,
           '-color_primaries', 'bt709', '-color_trc', 'bt709', '-colorspace', 'bt709', '-color_range', 'tv', '-video_track_timescale', 15360, t)
        t.rename(out); return out
    def sound(s, sh):
        """Звук плана: срез с запасом под кроссфейд, подъём до целевой громкости, шумоподавление только для тихих записей."""
        x0 = sh['src'][sh.get('ai', 0)]; pre = min(x0['t'], PAD+sh.get('lead', 0)); t0 = x0['t']-pre; t1 = min(s.F.clips[x0['c']]['duration'], x0['t']+sh['n']/FPS*sh.get('sp', 1)+PAD+sh.get('lag', 0)); live = sh['a'] == 'live'
        p = s.F.work/f"cache/a_{md([x0['c'], t0, t1, sh['a'], sh.get('g', 0), sh.get('hp'), 1])}.npy"
        if p.exists(): x = np.load(p)
        else:
            w = wave.open(str(s.F.wav(x0['c']))); w.setpos(min(w.getnframes(), int(t0*SR))); x = np.frombuffer(w.readframes(int((t1-t0)*SR)), '<i2').reshape(-1, 2)/32768.
            if len(x) < SR//20: return None
            x = np.stack([band(x[:, c], sh.get('hp', 95 if live else 120), 15500, .6) for c in (0, 1)], 1); q = int(.45*SR); L = lufs(np.pad(x, ((0, max(0, q-len(x))), (0, 0)))) if np.abs(x).max() > 1e-4 else -70
            if not np.isfinite(L): L = -70
            g = float(np.clip((-17.5 if live else -27)-L, -30, 24 if live else 12))
            if g > 11:   # часть исходного звука остаётся, чтобы паузы не проваливались в тишину
                wet = np.frombuffer(ff('-f', 'f32le', '-ar', SR, '-ac', 2, '-i', '-', '-af', f'afftdn=nr={min(20, g):.0f}:nf={max(-70, min(-22, L-14)):.0f}:tn=1', '-f', 'f32le', '-', data=x.astype('<f4').tobytes()), '<f4').reshape(-1, 2).astype(float); n = min(len(wet), len(x)); x = .68*wet[:n]+.32*x[:n]
            x = limit(x*10**((g+sh.get('g', 0))/20), -4 if live else -12); np.save(p, x)
        x = x.copy(); n = min(len(x), int((PAD*2 if pre >= PAD else .03)*SR)); x[:n] *= np.sin(np.linspace(0, np.pi/2, n))[:, None]; n = min(len(x), int(PAD*2*SR)); x[-n:] *= np.cos(np.linspace(0, np.pi/2, n))[:, None]; return x, -int(pre*SR)
    def music(s, cue):
        p = s.F.work/f'cache/m_{md([cue, s.code])}.npy'
        if not p.exists(): np.save(p, themes.compose(cue['theme'], [tuple(x) for x in cue['sections']], cue['seed']).astype('f4'))
        return np.load(p).astype(float)
    def mix(s, ch):
        sh = [x for g in ch['segments'] for x in g['shots']]; N = ch['frames']*SPF; voice = np.zeros((N+TAIL, 2)); mus = np.zeros((N+TAIL, 2)); env = np.zeros((N+TAIL)//100+1); at = i = 0
        while i < len(sh):
            j = i
            while j+1 < len(sh) and joined(sh[j], sh[j+1]): j += 1
            x = dict(sh[i], n=sum(q['n'] for q in sh[i:j+1]), lag=sh[j].get('lag', 0)); n = x['n']*SPF; r = None if x['a'] == 'mute' else s.sound(x)
            if r: y, o = r; p = max(0, at+o); y = y[max(0, -(at+o)):]; e = min(len(voice), p+len(y)); voice[p:e] += y[:e-p]
            if x['a'] == 'live': env[at//100:(at+n+int(x['lag']*SR))//100] = x.get('duck', -13)
            at += n; i = j+1
        for c in ch['cues']: y = s.music({k: c[k] for k in ('theme', 'sections', 'seed')}); p = c['frame']*SPF; e = min(len(mus), p+len(y)); mus[p:e] += y[:e-p]*10**(c['gain']/20)
        return voice, mus*10**(ramp(env, len(mus), .45)/20)[:, None]
    def concat(s, files, out):
        l = out.with_suffix('.txt'); l.write_text(''.join("file '%s'\n" % str(f).replace("'", "'\\''") for f in files)); ff('-f', 'concat', '-safe', 0, '-i', l, '-map', '0:v', '-c', 'copy', out); l.unlink()
    def chapter(s, ch):
        sh = [x for g in ch['segments'] for x in g['shots']]; uniq = list({md(x): x for x in sh}.values())
        for x in sh:   # титры рисуются до потоков, чтобы два плана не писали один файл
            if x.get('title'): s.title(x['title'])
            for q in x['src']:
                if s.final and not Path(s.F.clip(q['c'])['path']).exists(): die(f"нет файла {s.F.clips[q['c']]['path']} - подключи диск")
        with ThreadPoolExecutor(3 if s.final else 6) as ex: list(ex.map(s.video, uniq))
        s.concat([s.video(x) for x in sh], s.out/f"{ch['id']}_v.mp4"); v, m = s.mix(ch); np.save(s.out/f"audio/{ch['id']}_stems.npy", np.stack([v, m]).astype('f4')); print(ch['id'], f"{ch['frames']/FPS:.1f} с, {len(sh)} планов", flush=True)
    def film(s, E, out=None):
        """Главы встык, общая громкость -14 LUFS"""
        C = E['chapters']; N = sum(c['frames'] for c in C)*SPF; x = np.zeros((N+TAIL, 2)); at = 0
        for c in C: a = np.load(s.out/f"audio/{c['id']}_stems.npy").sum(0); e = min(len(x), at+len(a)); x[at:e] += a[:e-at]; at += c['frames']*SPF
        x = x[:N]
        for _ in range(4): x = limit(x*10**((-14-lufs(x))/20), -2.)
        f = min(N, int(.4*SR)); x[-f:] *= np.linspace(1, 0, f)[:, None]; w = s.out/'film.wav'; engine.save(str(w), x); s.concat([s.out/f"{c['id']}_v.mp4" for c in C], s.out/'film_v.mp4'); out = s.F.root/('film.mp4' if s.final else 'film_draft.mp4'); t = out.with_suffix('.t.mp4')
        ff('-i', s.out/'film_v.mp4', '-i', w, '-map', '0:v', '-map', '1:a', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '256k', '-ar', SR, '-movflags', '+faststart', t); t.replace(out); w.unlink(); print(out, f'{N/SR/60:.2f} мин')
