"""Темы фильма. compose(theme, sections) -> сигнал. sections: [(вид, доли)], вид: intro|build|full|groove|bed|end.
Сетка точная: доля = fpb кадров, поэтому склейки попадают в ритм. Мотив общий, меняются темп, тональность, инструменты."""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engine import *
TH = {
 'open':    dict(fpb=14, root=62, prog=[1,5,6,4], size=3, comp='arp',   bass='synco', drums='four',  mel='lead',   swing=0,   hum=4,  lufs=-15, rev=1.6),
 'road':    dict(fpb=16, root=57, prog=[1,4,6,5], size=3, comp='chug',  bass='eight', drums='back',  mel='pluck',  swing=.06, hum=6,  lufs=-16, rev=1.7),
 'city':    dict(fpb=18, root=58, prog=[1,6,2,5], size=4, comp='stab',  bass='walk',  drums='swing', mel='mallet', swing=.28, hum=8,  lufs=-16, rev=1.6),
 'beach':   dict(fpb=17, root=67, prog=[4,1,5,6], size=3, comp='marimba',bass='round',drums='beach', mel='mallet', swing=.12, hum=8,  lufs=-16, rev=1.8),
 'island':  dict(base='beach', prog=[1,6,4,5], mel='pluck'),
 'quiet':   dict(fpb=20, root=63, prog=[4,1,6,5], size=3, comp='drops', bass='long',  drums='soft',  mel='pluck',  swing=.08, hum=10, lufs=-17, rev=2.6),
 'evening': dict(fpb=22, root=65, prog=[1,6,4,5], size=4, comp='ep',    bass='long',  drums='brush', mel='epiano', swing=.22, hum=11, lufs=-17, rev=2.6),
 'final':   dict(fpb=24, root=62, prog=[1,5,6,4], size=3, comp='eparp', bass='long',  drums='grow',  mel='bell',   swing=.1,  hum=9,  lufs=-16, rev=2.8),
}
def theme(n):
    t = dict(TH[n]); return {**TH[t['base']], **t} if 'base' in t else t
LV = dict(comp=-13, pad=-21, bass=-11, drums=-9, tune=-13, tune2=-20); SD = dict(comp=.24, pad=.32, bass=0, drums=.07, tune=.38, tune2=.5)
OV = {'open': dict(comp=-12, drums=-8, tune=-16, tune2=-18), 'city': dict(comp=-15, tune=-11, drums=-11), 'quiet': dict(comp=-13, tune=-12, drums=-14, pad=-20), 'evening': dict(comp=-14, drums=-13, tune=-12, bass=-12), 'final': dict(comp=-15, pad=-19, tune=-13, drums=-12), 'road': dict(comp=-15, tune=-11), 'beach': dict(tune=-10), 'island': dict(tune=-11)}
def compose(name, sections, seed=1):
    T = theme(name); R = T['root']; total = sum(b for _, b in sections); s = Song(T['fpb'], total, seed, T['swing'], T['hum'], tail=4.5)
    bars = []; at = 0
    for si, (kind, n) in enumerate(sections):
        k = 0
        while k < n - 1e-6: L = min(4, n-k); bars.append((at+k, L, kind, k//4, k+4 >= n, sections[si+1][0] if si+1 < len(sections) else None, si)); k += L
        at += n
    pr = T['prog']; degs = [pr[i % len(pr)] for i in range(len(bars))]
    if bars[-1][2] == 'end': degs[-1] = 1
    if len(bars) > 1 and bars[-1][2] == 'end' and bars[-2][2] == 'end': degs[-2] = 4
    lo = {62: 57, 57: 57, 58: 56, 67: 59, 63: 58, 65: 55}[R]; mel_count = 0
    for i, (b, L, kind, k, last, nxt, si) in enumerate(bars):
        d = degs[i]; ch = chord(R, d, T['size'], lo); tri = chord(R, d, 3, lo); rt = 38+(deg(R, d)-38) % 12; fin = kind == 'end' and i == len(bars)-1
        on = lambda xs: [x for x in xs if x < L-.01]; drums = kind in ('build', 'full', 'groove'); bed = kind == 'bed'; c = T['comp']
        for n in tri: s.note('pad', b, L, n, .5 if not bed else .42)
        # аккомпанемент
        if fin:
            for q, n in enumerate(ch+[ch[0]+12]): s.note('epiano' if c in ('ep', 'eparp', 'stab', 'drops') else 'pluck', b+.05*q, L, n, .55, pan=-.2+.1*q, bus='comp')
        elif bed:
            for x in on([0, 2.5]):
                for q, n in enumerate(tri): s.note('epiano', b+x+.04*q, 1.6, n, .36 if x == 0 else .26, pan=-.2+.2*q, bus='comp')
        elif c == 'arp':
            for j in range(int(L*2)):
                for q, n in enumerate(ch if j in (0, 3, 6) else [ch[(j*2) % 3]+12]): s.note('pluck', b+j*.5+q*.02, .5, n, .6 if j % 2 == 0 else .45, pan=.45*(-1)**j, bus='comp')
        elif c == 'chug':
            for j in range(int(L*2)):
                for q, n in enumerate(ch[:2] if j % 4 else ch): s.note('pluck', b+j*.5+q*.012, .2, n, (.62, .34, .46, .4)[j % 4], pan=-.4, bus='comp')
            for x in on([.5, 1.5, 3]): s.note('epiano', b+x, .5, ch[k % 3]+12, .32, pan=.45, bus='comp')
        elif c == 'stab':
            for x, l, v in ((0, .9, .5), (1.5, .3, .42), (2.5, .9, .46), (3.5, .3, .34)):
                if x < L: [s.note('epiano', b+x+.015*q, l, n, v, pan=-.25+.12*q, bus='comp') for q, n in enumerate(ch)]
        elif c == 'marimba':
            for j, (x, q) in enumerate(((0, 0), (.75, 2), (1.5, 1), (2, 0), (2.75, 2), (3.5, 1))):
                if x < L: s.note('mallet', b+x, .5, ch[q]+12*(j == 3), .58 if j in (0, 3) else .44, pan=-.35, bus='comp')
            if drums:
                for x in on([.5, 1.5, 2.5, 3.5]): [s.note('pluck', b+x+.015*q, .25, n, .3, pan=.4, bus='comp') for q, n in enumerate(ch)]
        elif c == 'drops':
            for j, x in enumerate(on([0, 1, 1.5, 2.5, 3])): s.note('pluck' if j % 2 else 'epiano', b+x, 1, ch[(j+k) % 3]+12*(j % 3 == 1), .5-.05*j, pan=.4*(-1)**j, bus='comp')
        elif c == 'ep':
            for x, l, v in ((0, 1.4, .58), (1.5, .5, .4), (2.5, 1.3, .5)):
                if x < L: [s.note('epiano', b+x+.03*q, l, n, v, pan=-.15+.1*q, bus='comp') for q, n in enumerate(ch)]
        elif c == 'eparp':
            for j in range(int(L*2)): s.note('epiano', b+j*.5, 1.1, (ch+[ch[0]+12, ch[1]+12])[(0, 1, 2, 3, 4, 3, 2, 1)[j % 8]], .5 if j % 4 == 0 else .36, pan=.3*(-1)**j, bus='comp')
        # бас
        if fin: s.note('bass', b, L, rt, .7)
        elif kind != 'bed' and not (kind == 'intro' and k < 1):
            P = {'synco': [(x, .45, 0) for x in (0, .75, 1.5, 2, 2.75, 3.5)], 'eight': [(x*.5, .42, 12*(x == 7)) for x in range(8)], 'walk': [(0, .9, 0), (1, .9, 4 if (deg(R, d+2)-deg(R, d)) == 4 else 3), (2, .9, 7), (3, .9, 9 if (deg(R, d+2)-deg(R, d)) == 4 else 10)],
                 'round': [(0, 1.2, 0), (1.5, .45, 0), (2, .9, 7), (3.5, .4, 0)], 'long': [(0, 1.4, 0), (2, .9, 0), (3.5, .45, 7)]}[T['bass']]
            for x, l, o in P:
                if x < L: s.note('bass', b+x, min(l, L-x), rt+o, .76 if x == 0 else .66)
        # ударные
        dr = T['drums']; hv = kind == 'full' or kind == 'groove'
        if drums:
            if dr == 'four':
                for x in on([0, 1, 2, 3]): s.drum('kick', b+x, .95)
                for x in on([j*.5 for j in range(8)]): s.drum('hat', b+x, .75 if x % 1 else .4, pan=.2)
                if hv: [s.drum('clap', b+x, .8) for x in on([1, 3])]; [s.drum('shaker', b+x, .5 if x % 1 == .5 else .28, pan=-.3) for x in on([j*.25 for j in range(16)])]
            elif dr == 'back':
                for x in on([0, 1.75, 2] if hv else [0, 2]): s.drum('kick', b+x, .9 if x != 1.75 else .5)
                if hv: [s.drum('snare', b+x, .62) for x in on([1, 3])]
                for x in on([j*.5 for j in range(8)]): s.drum('hat', b+x, .6 if x % 1 == 0 else .42, pan=.25)
                for x in on([j*.25 for j in range(16)]): s.drum('shaker', b+x, .34 if x % .5 else .2, pan=-.3)
            elif dr == 'swing':
                for x in on([0, 1.5, 2.5]): s.drum('kick', b+x, .75 if x == 0 else .5)
                for x in on([1, 3]): s.drum('brush', b+x, .9, pan=.1); hv and s.drum('rim', b+x, .55, pan=-.1)
                for x in on([0, 1, 1.5, 2, 3, 3.5]): s.drum('hat', b+x, .55 if x % 1 == 0 else .35, pan=.3)
            elif dr == 'beach':
                for x in on([0, 2, 2.5]): s.drum('kick', b+x, .7 if x != 2.5 else .45)
                for x in on([1, 3]): s.drum('rim', b+x, .7, pan=.15); hv and s.drum('clap', b+x, .33)
                for x in on([j*.25 for j in range(16)]): s.drum('shaker', b+x, {0: .8, .25: .3, .5: .55, .75: .35}[x % 1], pan=.35)
            else:
                g = {'soft': .6, 'brush': .85, 'grow': .6+.1*min(4, k)}[dr]
                for x in on([0, 2.5]): s.drum('kick', b+x, (.65 if x == 0 else .42)*min(1.2, g+.2))
                if dr != 'soft' or hv: [s.drum('brush', b+x, .85*g, pan=.1) for x in on([1, 3])]
                if dr == 'grow' and k >= 4: [s.drum('snare', b+x, .3) for x in on([1, 3])]
                for x in on([j*.5 for j in range(8)]): s.drum('shaker', b+x, (.5 if x % 1 == 0 else .32)*g, pan=.3)
            if last and nxt in ('full', 'groove') and L == 4: [s.drum('snare' if dr in ('four', 'back') else 'brush', b+2+j*.25, .2+.06*j) for j in range(8)]
        # мелодия: мотив на каждые 2 такта, A и B чередуются; вторая краска подключается с повтором
        if kind == 'full' and k % 2 == 0 and not (last and L < 4):
            two = i+1 < len(bars) and bars[i+1][2] == 'full' and bars[i+1][6] == si and bars[i+1][1] == 4
            cs = [chord(R, degs[i], T['size'], lo), chord(R, degs[i+1], T['size'], lo) if two else ch]
            w = MOTIF if mel_count % 2 == 0 else MOTIF_B; up = 12 if R <= 58 or T['mel'] in ('epiano',) else 0
            for x, l, m in motif(R, cs, w):
                if x >= 4 and not two: continue
                m += up
                s.note(T['mel'], b+x, l*.95, m, .7, pan=.12, bus='tune')
                if mel_count >= 2 or T['mel'] in ('lead', 'bell'): s.note('bell' if T['mel'] != 'bell' else 'epiano', b+x, l, m+(12 if T['mel'] == 'lead' else 0), .42, pan=-.25, bus='tune2')
            mel_count += 1
        if kind == 'end':
            up = 12 if R <= 58 or T['mel'] == 'epiano' else 0; inst = 'bell' if T['mel'] in ('lead', 'bell') else T['mel']
            line = ((0, 4, 1),) if fin else ((0, 1, 6), (1, 1, 5), (2, 1, 3), (3, 1, 2))
            for x, l, n in line:
                if x < L: s.note(inst, b+x, l, deg(R, n)+up, .6, bus='tune')
            if fin and dr in ('four', 'back'): s.drum('kick', b, .8)
    lv = {**LV, **OV.get(name, {})}
    # целевая громкость по самой полной части; подложка остаётся тише естественно
    return s.mix(lv, SD, duck=('pad', 'bass', 'comp') if T['drums'] == 'four' else ('pad',), duck_amt=.35 if T['drums'] == 'four' else .2, rev=T['rev'], target=T['lufs'])
if __name__ == '__main__':
    import os
    d = os.path.dirname(os.path.abspath(__file__))+'/test'; os.makedirs(d, exist_ok=True)
    for n in TH: x = compose(n, [('intro', 8), ('build', 8), ('full', 32), ('bed', 10), ('full', 16), ('end', 8)]); save(f'{d}/{n}.wav', x)
