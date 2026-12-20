"""Синтезатор на numpy. 48 кГц, стерео. Доля = целое число кадров 30 fps (1 кадр = 1600 сэмплов), поэтому сетка точна до сэмпла."""
import numpy as np
SR = 48000; FRAME = 1600
def hz(m): return 440 * 2 ** ((m - 69) / 12)
def tt(d): return np.arange(int(d * SR)) / SR
def edges(x, a=.004, r=.03):
    n, k = min(len(x), max(2, int(a * SR))), min(len(x), max(2, int(r * SR)))
    x[:n] *= .5 - .5 * np.cos(np.pi * np.arange(n) / n); x[-k:] *= .5 + .5 * np.cos(np.pi * np.arange(1, k + 1) / k); return x
def band(x, lo=0, hi=SR, soft=.35):
    """Полосовой фильтр с мягкими краями (в спектре)."""
    n = len(x); X = np.fft.rfft(x, n * 2); f = np.fft.rfftfreq(n * 2, 1 / SR) + 1e-9
    g = 1 / (1 + (lo / f) ** (2 / soft)) if lo else 1.
    return np.fft.irfft(X * g / (1 + (f / hi) ** (2 / soft)), n * 2)[:n]
# --- инструменты: (midi, длительность с, сила 0..1) -> моно ---
def epiano(m, d, v):
    f = hz(m); t = tt(d + .35); e = np.exp(-t * (1.1 + f / 900)); b = .5 + v
    x = np.sin(2*np.pi*f*t + 1.25*b*np.exp(-t*3.2)*np.sin(2*np.pi*f*t)) * e
    x += .10 * b * np.exp(-t*14) * np.sin(2*np.pi*f*7.01*t) * (f*7 < 12000)
    rel = np.where(t < d, 1, np.exp(-(t - d) * 14)); return edges(x * rel, .003, .04) * v
def pluck(m, d, v, bright=1.):
    f = hz(m); t = tt(max(d, .5) + .9); x = np.zeros_like(t)
    for k in range(1, int(min(22, 9000 / f)) + 1):
        a = np.sin(np.pi * k * .19) / k ** (1.45 - .35 * v * bright)
        x += a * np.exp(-t * (1.6 + .55 * k ** 1.25 + f / 500)) * np.sin(2*np.pi*f*k*np.sqrt(1 + .00012*k*k)*t + k)
    return edges(x * np.where(t < d + .5, 1, np.exp(-(t - d - .5) * 9)), .002, .05) * v
def mallet(m, d, v):
    f = hz(m); t = tt(1.3)
    return edges((np.sin(2*np.pi*f*t)*np.exp(-t*(3.2+f/450)) + .28*v*np.sin(2*np.pi*f*3.93*t)*np.exp(-t*16) + .07*np.sin(2*np.pi*f*9.5*t)*np.exp(-t*45)*(f*9.5 < 14000)), .002, .1) * v
def bell(m, d, v):
    f = hz(m); t = tt(2.6)
    return edges(sum(a*np.sin(2*np.pi*f*r*t)*np.exp(-t*k) for r, a, k in ((1, 1, 1.9), (2.0, .35, 2.8), (3.01, .16, 4.5), (4.2, .05, 8))), .003, .3) * v * .8
def lead(m, d, v):
    f = hz(m); t = tt(d + .25); vib = .0035 * np.clip((t - .25) * 4, 0, 1) * np.sin(2*np.pi*5.1*t)
    ph = 2*np.pi*f*np.cumsum(1 + vib) / SR
    x = sum(np.sin(k*ph) / k**2.1 for k in (1, 2, 3, 4, 5)); e = np.minimum(1, t/.03) * (.72 + .28*np.exp(-t*4))
    return edges(x * e * np.where(t < d, 1, np.exp(-(t-d)*16)), .004, .05) * v
def bass(m, d, v):
    f = hz(m); t = tt(d + .08)
    x = np.sin(2*np.pi*f*t) + .42*np.exp(-t*3)*np.sin(4*np.pi*f*t) + .16*np.exp(-t*7)*np.sin(6*np.pi*f*t)
    return edges(np.tanh(1.5*x*(.55 + .45*np.exp(-t*3.5)))*np.where(t < d, 1, np.exp(-(t-d)*50)), .005, .03) * v
def pad(m, d, v, seed=0):
    """Стерео: расстроенные голоса, медленная атака."""
    f = hz(m); t = tt(d + 1.4); r = np.random.default_rng(int(m) * 7 + seed); out = []
    env = np.minimum(1, t / min(.9, d * .45 + .05)) ** 1.4 * np.where(t < d, 1, np.exp(-(t - d) * 3.2))
    for ch in (0, 1):
        x = 0
        for det in (-.0032, 0, .0029):
            f2 = f * (1 + det + (ch - .5) * .0016); p = r.uniform(0, 6.28, 9)
            for k in range(1, 9):
                if f2 * k < 6500: x = x + np.sin(2*np.pi*f2*k*t + p[k]) / k**1.75 * (1 + .25*np.sin(2*np.pi*(.11 + .03*k)*t + p[0]))
        out.append(edges(x * env, .02, .2) * v * .33)
    return np.stack(out, 1)
def kick(v, deep=1.):
    t = tt(.42); ph = 2*np.pi*(46*t + (95/28)*(1 - np.exp(-t*28)))
    return edges(np.sin(ph)*np.exp(-t*(8.5/deep)) + .12*np.exp(-t*300), .001, .08) * v
def noise(d, seed): return np.random.default_rng(seed).standard_normal(int(d * SR))
def snare(v, s=0):
    t = tt(.28); return edges(.55*band(noise(.28, s), 900, 8500)*np.exp(-t*17) + .5*np.sin(2*np.pi*185*t)*np.exp(-t*26), .001, .05) * v * .7
def clap(v, s=0):
    t = tt(.3); e = sum(np.where(t >= o, np.exp(-(t-o)*k), 0) for o, k in ((0, 160), (.011, 160), (.023, 19)))
    return edges(band(noise(.3, s), 800, 6500)*e, .001, .06) * v * .42
def brush(v, s=0):
    t = tt(.3); return edges(band(noise(.3, s), 1500, 7000)*np.minimum(1, t/.02)*np.exp(-t*15), .004, .08) * v * .4
def hat(v, s=0, op=False):
    d = .3 if op else .08; t = tt(d); return edges(band(noise(d, s), 7000, 15000)*np.exp(-t*(11 if op else 55)), .001, .02) * v * .3
def shaker(v, s=0):
    t = tt(.1); return edges(band(noise(.1, s), 4500, 12000)*np.sin(np.pi*np.minimum(1, t/.09))**1.5, .004, .02) * v * .26
def rim(v, s=0):
    t = tt(.09); return edges(np.sin(2*np.pi*1650*t)*np.exp(-t*80) + .5*np.sin(2*np.pi*820*t)*np.exp(-t*60), .001, .02) * v * .4
PITCHED = dict(epiano=epiano, pluck=pluck, mallet=mallet, bell=bell, lead=lead, bass=bass, pad=pad)
DRUMS = dict(kick=kick, snare=snare, clap=clap, brush=brush, hat=hat, shaker=shaker, rim=rim)
def reverb(x, dur=2.0, tone=5500, pre=.018, seed=5):
    n = int(dur * SR); t = np.arange(n) / SR; out = np.zeros((len(x) + n + int(pre*SR), 2)); N = 2 ** int(np.ceil(np.log2(len(out))))
    for ch in (0, 1):
        w = np.random.default_rng(seed + ch).standard_normal(n)
        ir = band(w, 180, 900)*np.exp(-t*5.2/dur) + band(w, 900, tone)*np.exp(-t*8/dur); ir *= np.minimum(1, t/.012); ir /= np.sqrt((ir**2).sum())
        y = np.fft.irfft(np.fft.rfft(x[:, ch], N)*np.fft.rfft(ir, N), N); k = int(pre*SR); out[k:, ch] = y[:len(out)-k]
    return out
class Song:
    """fpb - кадров на долю. Ноты ставятся в долях; human - разброс по времени (мс) и силе; swing 0..0.33 - сдвиг слабых восьмых."""
    def __init__(s, fpb, beats, seed=1, swing=0., human_ms=6, tail=3.):
        s.spb = fpb * FRAME; s.fpb = fpb; s.beats = beats; s.n = int(beats*s.spb + tail*SR); s.bus = {}; s.r = np.random.default_rng(seed); s.swing = swing; s.h = human_ms; s.kicks = []; s.cache = {}; s.log = []
    def pos(s, b, tight=False):
        f = b % 1
        if abs(f - .5) < .01: b += s.swing * .5
        elif abs(f - .25) < .01 or abs(f - .75) < .01: b += s.swing * .25
        return max(0, int(b*s.spb + (0 if tight else s.r.normal(0, s.h/1000)*SR)))
    def put(s, bus, x, at, gain, pan=0.):
        b = s.bus.setdefault(bus, np.zeros((s.n, 2)))
        if x.ndim == 1: x = x[:, None] * np.array([np.cos((pan+1)*np.pi/4), np.sin((pan+1)*np.pi/4)]) * 1.2
        k = min(len(x), s.n - at)
        if k > 0: b[at:at+k] += x[:k] * gain
    def note(s, inst, b, d, m, v=.7, pan=0., bus=None):
        v = float(np.clip(v * (1 + s.r.normal(0, .07)), .05, 1)); q = round(v, 1) or .1; key = (inst, m, round(d*s.spb), q)
        if key not in s.cache: s.cache[key] = PITCHED[inst](m, d*s.spb/SR, q)
        s.put(bus or inst, s.cache[key], s.pos(b), v/q, pan); s.log.append((inst, b, d, m, v))
    def drum(s, kind, b, v=.8, pan=0., bus='drums', **k):
        v = float(np.clip(v * (1 + s.r.normal(0, .06 if kind == 'kick' else .13)), .03, 1)); at = s.pos(b, kind in ('kick', 'clap', 'snare'))
        if kind == 'kick': s.kicks.append(at)
        s.put(bus, DRUMS[kind](1., **k) if kind == 'kick' else DRUMS[kind](1., s.r.integers(6), **k), at, v, pan)
    def mix(s, levels, sends, duck=(), duck_amt=.35, rev=2., target=-16.):
        out = np.zeros((s.n, 2)); send = np.zeros((s.n, 2)); g = np.ones(s.n); t = np.arange(int(.34*SR))/SR; shape = 1 - duck_amt*np.minimum(1, t/.008)*np.clip(1-(t-.008)/.32, 0, 1)**1.5
        for k in s.kicks: e = min(s.n, k+len(shape)); g[k:e] = np.minimum(g[k:e], shape[:e-k])
        for name, b in s.bus.items():
            x = b * 10 ** (levels.get(name, -12) / 20)
            if name in duck: x = x * g[:, None]
            out += x; send += x * sends.get(name, 0)
        out += reverb(send, rev)[:s.n]
        return master(out, target)
def kweight_power(x):
    """Мощность с K-взвешиванием BS.1770 (АЧХ обоих фильтров применяется в спектре)."""
    n = len(x); X = np.fft.rfft(x, axis=0); z = np.exp(-2j*np.pi*np.fft.rfftfreq(n))
    h1 = (1.53512485958697 - 2.69169618940638*z + 1.19839281085285*z*z)/(1 - 1.69065929318241*z + .73248077421585*z*z)
    h2 = (1 - 2*z + z*z)/(1 - 1.99004745483398*z + .99007225036621*z*z)
    return (np.fft.irfft(X*(h1*h2)[:, None], n, axis=0)**2).sum(1)
def lufs(x):
    p = kweight_power(x); c = np.concatenate([[0], np.cumsum(p)]); w = int(.4*SR); i = np.arange(0, max(1, len(p)-w), w//4); m = (c[np.minimum(i+w, len(p))]-c[i])/w
    m = m[m > 10**((-70+.691)/10)]; m = m[m > m.mean()*.1]; return -.691 + 10*np.log10(m.mean())
def limit(x, ceil_db=-2.):
    c = 10**(ceil_db/20); p = np.abs(x).max(1); w = int(.004*SR); n = len(p)
    q = np.lib.stride_tricks.sliding_window_view(np.pad(p, w, mode='edge'), 2*w+1).max(1); g = np.minimum(1, c/np.maximum(q, 1e-9))
    k = np.hanning(2*w+1); k /= k.sum(); g2 = np.convolve(np.pad(g, w, mode='edge'), k, 'valid')
    return x * np.minimum(g2, 1)[:, None]
def master(x, target=-16.):
    x = np.stack([band(x[:, c], 28, 17000, .5) + .75*band(x[:, c], 2800, 17000, 1.) for c in (0, 1)], 1)  # обрез инфраниза + мягкая полка ~+5 дБ сверху
    for _ in range(3): x = limit(np.tanh(x*10**((target-lufs(x))/20)*.8)/.8)
    f = int(.005*SR); x[:f] *= np.linspace(0, 1, f)[:, None]; f = int(.03*SR); x[-f:] *= np.linspace(1, 0, f)[:, None]; return x
def save(path, x):
    import wave
    d = np.random.default_rng(0).triangular(-1, 0, 1, x.shape)
    with wave.open(path, 'wb') as w: w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(np.clip(np.round(x*32767+d), -32768, 32767).astype('<i2').tobytes())
# --- гармония и общий мотив фильма ---
MAJ = [0, 2, 4, 5, 7, 9, 11]
def deg(root, n): n -= 1; return root + 12*(n//7) + MAJ[n % 7]
def chord(root, d, size=3, lo=None):
    """Аккорд на ступени d; lo - ближайшее обращение не ниже этой ноты."""
    ns = [deg(root, d+2*i) for i in range(size)]
    if lo is not None: ns = sorted(lo + (n-lo) % 12 for n in ns)
    return ns
MOTIF = [(0, 1, 5), (1, 1, 8), (2, .5, 7), (2.5, 1.5, 5), (4, 1, 6), (5, 1, 8), (6, 2, 5)]   # доля, длина, ступень: «соль-до-си-соль, ля-до-соль»
MOTIF_B = [(0, 1, 10), (1, 1, 9), (2, .5, 8), (2.5, 1.5, 6), (4, 1, 6), (5, 1, 8), (6, 2, 9)]
def motif(root, chords, which=MOTIF, bar=4):
    """Мотив, подстроенный под аккорды: долгие и сильные ноты притягиваются к ближайшему аккордовому тону."""
    out = []
    for b, d, n in which:
        m = deg(root, n); c = {x % 12 for x in chords[int(b//bar) % len(chords)]}
        if ((b % 2 == 0 or d >= 1.5) or (m-1) % 12 in c) and m % 12 not in c: m = min((m+k for k in range(-4, 5) if (m+k) % 12 in c), key=lambda q: (abs(q-m), -q))
        out.append((b, d, m))
    return out
