"""plan.py проекта -> edit.json: проверка длин, подгонка музыкальных кусков под сетку долей."""
import themes
from core import *
def build(F):
    src = F.root/'plan.py'
    if not src.exists(): die(f'нет {src}')
    C, err, fit = [], [], []
    def S(src, b=None, d=None, lay=None, a='amb', **k):
        src = [src] if isinstance(src, tuple) else list(src); one = len(src) == 1; out = []
        for s in src: out.append({'c': s[0], 't': s[1], **(s[2] if len(s) > 2 else {}), **({f: k[f] for f in ('fx', 'fy', 'z', 'rot') if f in k} if one else {})})
        for f in ('fx', 'fy', 'z', 'rot'): k.pop(f, None)
        if (b is None) == (d is None): die(f'план {src}: нужна длина в долях b или в секундах d, что-то одно')
        return {'src': out, 'b': b, 'd': d, 'lay': lay or 'fill', 'a': a, **k}
    def L(*a, **k): return S(*a, a='live', **k)
    def G(shots, theme=None, kind=None, **k):
        if theme and theme not in themes.TH: die(f'нет темы {theme}, есть {list(themes.TH)}')
        if theme and kind not in ('intro', 'build', 'full', 'groove', 'bed', 'end'): die(f'вид куска {kind}: intro build full groove bed end')
        return {'theme': theme, 'kind': kind, 'shots': shots, **k}
    def chapter(id, name, segs): C.append({'id': id, 'name': name, 'segments': segs})
    exec(compile(src.read_text(), str(src), 'exec'), dict(S=S, L=L, G=G, chapter=chapter))
    for ci, ch in enumerate(C):
        f0 = 0; ch['cues'] = []; cue = None
        for g in ch['segments']:
            th = g['theme']; fpb = themes.theme(th)['fpb'] if th else None; tot = 0
            for s in g['shots']:
                if s['b'] and not th: die(f"{ch['id']}: длина в долях без темы, клип {s['src'][0]['c']}")
                s['n'] = int(round(s['b']*fpb)) if s['b'] else int(round(s['d']*FPS)); tot += s['n']; [F.clip(x['c']) for x in s['src']]
            if th:
                want = max(1, round(tot/(2*fpb)))*2*fpb
                if want != tot:   # под сетку подгоняется последний план куска или flex=номер
                    s = g['shots'][g.get('flex', len(g['shots'])-1)]; room = min(int((F.clips[x['c']]['duration']-x['t'])*FPS/s.get('sp', 1)) for x in s['src']); new = s['n']+want-tot
                    if new > room: new -= 2*fpb
                    if new < 10: err.append(f"{ch['id']}: кусок с клипом {s['src'][0]['c']} не укладывается в сетку, поменяй длины"); new = s['n']
                    fit.append(f"{ch['id']} клип {s['src'][0]['c']} {(new-s['n'])/FPS:+.2f}с"); tot += new-s['n']; s['n'] = new
                if g.get('new') or cue is None or cue['theme'] != th or cue['end'] != f0:
                    cue = {'theme': th, 'sections': [], 'seed': 13+ci*7+len(ch['cues']), 'frame': f0, 'gain': g.get('gain', 0)-1.5, 'end': f0}; ch['cues'].append(cue)
                cue['sections'].append([g['kind'], tot//fpb]); cue['end'] = f0+tot
            for s in g['shots']:
                for x in s['src']:
                    over = x['t']+s['n']/FPS*s.get('sp', 1)-F.clips[x['c']]['duration']
                    if over > .06: err.append(f"{ch['id']}: клип {x['c']} с {x['t']} короче плана на {over:.2f} с")
            f0 += tot
        ch['frames'] = f0
    if err: die('\n'.join(err))
    (F.root/'edit.json').write_text(json.dumps({'chapters': C}, ensure_ascii=False, indent=1)); at = 0; use = {}
    for ch in C:
        print(ch['id'], f"{at//FPS//60}:{at//FPS%60:02d}", f"{ch['frames']/FPS:.1f}с", ch['name']); at += ch['frames']
        for g in ch['segments']:
            for s in g['shots']:
                for x in s['src']: use.setdefault(x['c'], []).append((x['t'], x['t']+s['n']/FPS*s.get('sp', 1), ch['id']))
    print(f'всего {at/FPS/60:.2f} мин, клипов {len(use)} из {len(F.clips)}'); print('подгонка под доли:', '; '.join(fit) or 'нет')
    rep = [f'{c} ({a[2]} и {b[2]})' for c, v in use.items() for i, a in enumerate(sorted(v)) for b in sorted(v)[i+1:] if min(a[1], b[1])-max(a[0], b[0]) > .3]
    if rep: print('один и тот же момент дважды (норма только для вступления и финальной нарезки):', ', '.join(rep))
