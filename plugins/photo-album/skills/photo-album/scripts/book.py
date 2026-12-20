# /// script
# requires-python = ">=3.10"
# dependencies = ["pillow>=10.1", "pillow-heif>=0.16", "mapbox-vector-tile>=2"]
# ///
"""Альбом-книга с картами и файлами для печати.

stops  ALBUM                        остановки маршрута: номера, даты, координаты (без интернета)
places ALBUM [--numbers 1,5,9]      что рядом с точкой съёмки, для адресов; проверка времени
build  ALBUM [--card 5x7] [--sheet A4] [--no-maps]   собрать всё по book.json и проверить
"""
import argparse, csv, gzip, html, json, math, re, tempfile, time, urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from PIL import Image, ImageCms, ImageDraw, ImageFont
import mapbox_vector_tile as mvt
from album import L10N, WORKERS, dates, die, load, read_index

DPI = 300
CLIMB = 500  # перепад высот в метрах, с которого в подписи идёт высота
ACC, INK, SOFT = (180, 64, 26), (29, 36, 34), (93, 104, 101)
TXT = {'ru': dict(toc='Содержание', route='Маршрут', of='из', map='карта', photo='Фото', list='Весь список с запасными кадрами', alt='{} м над уровнем моря',
                  spare='запас', swap='Чтобы поменять кадр, напишите, например: «замени {} на запас {}».'),
       'en': dict(toc='Contents', route='Route', of='of', map='map', photo='Photo', list='Full list with alternates', alt='{} m above sea level',
                  spare='alternate', swap='To swap a photo, write for example: "replace {} with alternate {}".')}
REF_W, REF_H = 340, 425  # размер карты, для которого раскладываются номера и подписи
esc = html.escape


def opt(path):
    return Path(path).expanduser().resolve()


def ll(r):
    return (float(r['lat']), float(r['lon'])) if r['lat'] and r['lon'] else None


def altitude(path):
    """Высота над уровнем моря в метрах из EXIF или None."""
    with Image.open(path) as im:
        g = im.getexif().get_ifd(0x8825)
    try:
        h = float(g[6])
        return round(-h if g.get(5) in (1, b'\x01', '\x01') else h)
    except (KeyError, TypeError, ValueError, ZeroDivisionError, OverflowError):
        return None


def km(a, b):
    p, q = math.radians(a[0]), math.radians(b[0])
    h = math.sin((q - p) / 2) ** 2 + math.cos(p) * math.cos(q) * math.sin(math.radians(b[1] - a[1]) / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))


# ---------- карта: данные ----------
CACHE = Path.home() / '.cache/photo-album/tiles'
UA = {'User-Agent': 'map-renderer/1.0', 'Accept-Encoding': 'gzip'}
_url = None


def fetch(url):
    for k in range(3):
        try:
            b = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60).read()
            return gzip.decompress(b) if b[:2] == b'\x1f\x8b' else b
        except OSError as e:
            err = e
            time.sleep(1 + k)
    die(f'карта не скачалась: {err}. Повтори позже или собери с --no-maps')


def tile(z, x, y):
    global _url
    f = CACHE / f'{z}_{x}_{y}.pbf'
    if not f.exists():
        _url = _url or json.loads(fetch('https://tiles.openfreemap.org/planet'))['tiles'][0]
        CACHE.mkdir(parents=True, exist_ok=True)
        t = f.with_suffix(f'.{time.time_ns()}')
        t.write_bytes(fetch(_url.format(z=z, x=x, y=y)))
        t.replace(f)
    b = f.read_bytes()
    return mvt.decode(b, default_options={'y_coord_down': True}) if b else {}


def wx(lon):
    return (lon + 180) / 360


def wy(lat):
    return (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2


# ---------- карта: рисунок ----------
LAND, WATER, GREEN = (241, 240, 235), (176, 203, 212), (212, 223, 202)
ROAD = {'rail': (1, (200, 200, 198)), 'tertiary': (1, (229, 223, 213)), 'secondary': (1.5, (225, 218, 206)),
        'primary': (2.2, (219, 209, 194)), 'trunk': (2.8, (212, 199, 181)), 'motorway': (3.4, (205, 190, 170))}


def frame(points, floor, pad):
    """Кадр 4:5 вокруг точек: (x0, y0, ширина, высота) в долях мира, floor в километрах."""
    xs, ys = [wx(p[1]) for p in points], [wy(p[0]) for p in points]
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    lat = sum(p[0] for p in points) / len(points)
    h = max(floor * 1000 / (40075016.7 * math.cos(math.radians(lat))), (max(ys) - min(ys)) * pad, (max(xs) - min(xs)) * pad * 1.25)
    return cx - h * .4, cy - h / 2, h * .8, h


def render(v, out, W=1500, H=1875):
    x0, y0, ww, hh = v
    z = min(14, max(2, round(math.log2(3.2 / ww))))
    n, SS = 2 ** z, 2
    k = W * SS / ww
    cv = Image.new('RGB', (W * SS, H * SS), LAND)
    ts = [(x, y) for x in range(int(x0 * n), int((x0 + ww) * n) + 1) for y in range(int(y0 * n), int((y0 + hh) * n) + 1)
          if 0 <= x < n and 0 <= y < n]
    tile(z, *ts[0])
    with ThreadPoolExecutor(WORKERS) as ex:
        T = dict(zip(ts, ex.map(lambda t: tile(z, *t), ts)))
    places = []
    for (tx, ty), D in T.items():
        l, t, r, b = (round((tx / n - x0) * k), round((ty / n - y0) * k), round(((tx + 1) / n - x0) * k), round(((ty + 1) / n - y0) * k))
        for layer, col in (('landcover', GREEN), ('park', GREEN), ('water', WATER)):
            if layer not in D:
                continue
            s, rings = (r - l) / D[layer]['extent'], []
            for f in D[layer]['features']:
                if layer == 'landcover' and f['properties'].get('class') not in ('wood', 'grass', 'forest'):
                    continue
                g = f['geometry']
                for p in {'Polygon': [g['coordinates']], 'MultiPolygon': g['coordinates']}.get(g['type'], []):
                    for i, ring in enumerate(p):
                        q = [(a * s, d * s) for a, d in ring]
                        if len(q) > 2:
                            rings.append((abs(sum(q[j - 1][0] * q[j][1] - q[j][0] * q[j - 1][1] for j in range(len(q)))), 0 if i else 255, q))
            m = Image.new('L', (r - l, b - t))
            dm = ImageDraw.Draw(m)
            for _, c, q in sorted(rings, key=lambda a: -a[0]):
                dm.polygon(q, fill=c)
            cv.paste(col, (l, t), m)
        ex_ = D.get('place', {}).get('extent', 1)
        for f in D.get('place', {}).get('features', []):
            if f['geometry']['type'] == 'Point':
                a, d = f['geometry']['coordinates']
                pr = f['properties']
                if 0 <= a < ex_ and 0 <= d < ex_:
                    places.append((pr.get('class'), pr.get('rank', 99), pr.get('name:ru'), pr.get('name:latin') or pr.get('name'),
                                   ((tx + a / ex_) / n - x0) / ww, ((ty + d / ex_) / n - y0) / hh))
    dr = ImageDraw.Draw(cv)
    for cls, (wd, col) in ROAD.items():
        for (tx, ty), D in T.items():
            if 'transportation' not in D:
                continue
            s, ox, oy = k / n / D['transportation']['extent'], (tx / n - x0) * k, (ty / n - y0) * k
            for f in D['transportation']['features']:
                g = f['geometry']
                if f['properties'].get('class') == cls:
                    for ln in {'LineString': [g['coordinates']], 'MultiLineString': g['coordinates']}.get(g['type'], []):
                        dr.line([(ox + a * s, oy + d * s) for a, d in ln], fill=col, width=round(wd * SS * 1.5), joint='curve')
    cv.resize((W, H), Image.LANCZOS).save(out, optimize=True)
    return places


ORDER = {c: i for i, c in enumerate(['city', 'town', 'island', 'borough', 'suburb', 'village', 'quarter', 'neighbourhood'])}


def merge(pts, v, w, h):
    """Точки ближе 9 px сливаются в одну с несколькими номерами."""
    P = []
    for n, (la, lo) in pts.items():
        x, y = (wx(lo) - v[0]) / v[2], (wy(la) - v[1]) / v[3]
        for g in P:
            if math.hypot((g['x'] - x) * w, (g['y'] - y) * h) < 9:
                g['n'].append(n)
                break
        else:
            P.append(dict(x=x, y=y, n=[n]))
    return P


def arrange(P, v, places, w, h, blocked, limit, conf, lang, warn):
    box = [(g['x'] * w - 8, g['y'] * h - 8, g['x'] * w + 8, g['y'] * h + 8) for g in P] + blocked

    def hit(b):
        return b[0] < 2 or b[1] < 2 or b[2] > w - 2 or b[3] > h - 2 or any(
            b[0] < c[2] and b[2] > c[0] and b[1] < c[3] and b[3] > c[1] for c in box)
    for g in sorted(P, key=lambda g: g['y']):
        rows_ = [g['n'][i:i + 5] for i in range(0, len(g['n']), 5)]
        g['cols'] = len(rows_[0])
        cw, ch, X, Y = 30 * g['cols'] + 2, 24 * len(rows_), g['x'] * w, g['y'] * h
        for dx, dy in [p for gap in (9, 20, 34) for p in (
                (gap, -ch / 2), (-gap - cw, -ch / 2), (-cw / 2, -ch - gap), (-cw / 2, gap), (gap, -ch - gap / 2),
                (gap, gap / 2), (-gap - cw, -ch - gap / 2), (-gap - cw, gap / 2))]:
            b = (X + dx, Y + dy, X + dx + cw, Y + dy + ch)
            if not hit(b):
                break
        else:
            warn.append(f"номера {g['n']} перекрываются на карте")
        box.append(b)
        g['dx'], g['dy'] = dx, dy
    own = [('city', -1, t, t, (wx(o) - v[0]) / v[2], (wy(a) - v[1]) / v[3]) for t, a, o in conf.get('labels', [])]
    out, seen = [], set(conf.get('hide', []))
    cand = own + sorted((p for p in places if p[0] in ORDER), key=lambda p: (ORDER[p[0]], p[1]))
    for latin in ([False, True] if lang == 'ru' else [True]):
        if latin and lang == 'ru' and len(out) >= 3:
            break
        for c, _, ru, la, x, y in cand:
            nm = re.sub(r' \(.*\)$', '', (la if latin else ru) or '')
            nm = conf.get('rename', {}).get(nm, nm)
            tw = len(nm) * 11 * .62 + 6
            b = (x * w - tw / 2, y * h - 8, x * w + tw / 2, y * h + 8)
            if nm and not nm[0].isdigit() and nm not in seen and len(out) < limit and not hit(b):
                box.append(b)
                seen.add(nm)
                out.append(dict(t=nm, x=x, y=y, c=c == 'city'))
    return out


def dense(P, pts, v):
    """Тесная группа точек, которой нужна врезка: номера и угол карты."""
    left, best = list(P), None
    while left:
        grp = [left.pop()]
        for g in grp:
            near = [q for q in left if math.hypot((q['x'] - g['x']) * REF_W, (q['y'] - g['y']) * REF_H) < 30]
            left = [q for q in left if q not in near]
            grp += near
        nums = [n for g in grp for n in g['n']]
        size = max((km(pts[a], pts[b]) for a in nums for b in nums), default=0)
        wide = max(max(g[c] for g in grp) - min(g[c] for g in grp) for c in 'xy')
        if len(nums) >= 3 and size > .3 and wide < .27 and (best is None or len(nums) > len(best)):
            best = nums
    if not best:
        return None
    u = frame([pts[n] for n in best], 1.2, 1.8)
    if u[3] > v[3] / 2.2:
        return None
    f = ((u[0] - v[0]) / v[2], (u[1] - v[1]) / v[3], u[2] / v[2], u[3] / v[3])
    for c in ('bl', 'br', 'tl', 'tr'):
        a, b = (0 if c[1] == 'l' else .54), (0 if c[0] == 't' else .54)
        rest = any(a - .04 < g['x'] < a + .49 and b - .04 < g['y'] < b + .49 for g in P if not set(g['n']) & set(best))
        if not rest and not (f[0] < a + .48 and f[0] + f[2] > a - .02 and f[1] < b + .48 and f[1] + f[3] > b - .02):
            return best, u, f, c
    return None


def city_map(album, key, pts, conf, lang, warn):
    v = frame(list(pts.values()), 12 if len(pts) == 1 else 9, 1.5)
    if 'center' in conf or 'km' in conf:
        c = conf.get('center') or [sum(p[i] for p in pts.values()) / len(pts) for i in (0, 1)]
        v = frame([c], conf.get('km', 14), 1)
    P = merge(pts, v, REF_W, REF_H)
    off = [n for g in P for n in g['n'] if not (.03 < g['x'] < .97 and .03 < g['y'] < .97)]
    if off:
        die(f'{key}: фото {off} вне карты, поправь map.center и map.km')
    d, blocked = {}, []
    ins = dense(P, pts, v) if conf.get('inset', True) else None
    if ins:
        nums, u, f, c = ins
        iw, ih = .46 * REF_W, .46 * REF_H
        a, b = (0 if c[1] == 'l' else REF_W - iw), (0 if c[0] == 't' else REF_H - ih)
        q = merge({n: pts[n] for n in nums}, u, iw, ih)
        pl = render(u, album / f'maps/{key}_in.png', 900, 1125)
        d['inset'] = dict(c=c, p=q, l=arrange(q, u, pl, iw, ih, [], 3, {**conf, 'labels': []}, lang, warn), fr=f)
        blocked = [(a - 4, b - 4, a + iw + 4, b + ih + 4), (f[0] * REF_W, f[1] * REF_H, (f[0] + f[2]) * REF_W, (f[1] + f[3]) * REF_H)]
        P = merge({n: p for n, p in pts.items() if n not in nums}, v, REF_W, REF_H)
    pl = render(v, album / f'maps/{key}.png')
    d['p'], d['l'] = P, arrange(P, v, pl, REF_W, REF_H, blocked, 10, conf, lang, warn)
    return d


# ---------- stops, places ----------
def cmd_stops(a):
    rows = read_index(opt(a.album))
    S, blind = [], []
    for n, r in rows.items():
        p = ll(r)
        if not p:
            blind.append(n)
        elif S and km(S[-1]['c'], p) < a.km:
            s = S[-1]
            s['n'].append(n)
            s['c'] = tuple(c + (q - c) / len(s['n']) for c, q in zip(s['c'], p))
        else:
            S.append(dict(n=[n], c=p))
    print(f'Остановок: {len(S)} (новая, если дальше {a.km} км от предыдущей)')
    for s in S:
        d = [rows[n]['datetime'][:10] for n in (s['n'][0], s['n'][-1])]
        print(f"  №{s['n'][0]}–{s['n'][-1]}  {d[0]} – {d[1]}  фото {len(s['n'])}, сюжетов {len({rows[n]['series'] for n in s['n']})}"
              f"  {s['c'][0]:.3f},{s['c'][1]:.3f}")
    if blind:
        print(f'Без координат {len(blind)}: {blind}')


NEAR = (('housenumber', 3, 60), ('transportation_name', 3, 200), ('poi', 5, 150), ('place', 4, 2500), ('park', 2, 600), ('aerodrome_label', 1, 4000))


def near(p):
    z = 14
    n = 2 ** z
    X, Y, mt = wx(p[1]) * n, wy(p[0]) * n, 40075016.7 * math.cos(math.radians(p[0])) / n
    best = {}
    for tx in range(int(X - .35), int(X + .35) + 1):
        for ty in range(int(Y - .35), int(Y + .35) + 1):
            D = tile(z, tx, ty)
            for lay, _, _ in NEAR:
                for f in D.get(lay, {}).get('features', []):
                    pr, g, ex = f['properties'], f['geometry'], D[lay]['extent']
                    names = [pr.get('housenumber')] if lay == 'housenumber' else list(dict.fromkeys(
                        x for x in (pr.get('name:latin'), pr.get('name:ru'), pr.get('name')) if x))
                    if not names or not names[0]:
                        continue
                    c = g['coordinates']
                    lines = {'Point': [[c]], 'LineString': [c], 'MultiPoint': [[q] for q in c], 'MultiLineString': c}.get(g['type'], [])
                    d = 1e9
                    for ln in lines:
                        q = [((tx + u / ex - X) * mt, (ty + w / ex - Y) * mt) for u, w in ln]
                        for (ax, ay), (bx, by) in zip(q, q[1:] or q):
                            vx, vy = bx - ax, by - ay
                            L = vx * vx + vy * vy
                            t = max(0, min(1, -(ax * vx + ay * vy) / L)) if L else 0
                            d = min(d, math.hypot(ax + t * vx, ay + t * vy))
                    key = (lay, '/'.join(str(x) for x in names))
                    best[key] = min(best.get(key, 1e9), d)
    out = []
    for lay, top, lim in NEAR:
        r = sorted((d, k[1]) for k, d in best.items() if k[0] == lay and d < lim)[:top]
        if r:
            out.append(f"  {lay.split('_')[0]}: " + '; '.join(f'{d:.0f} м {t}' for d, t in r))
    return '\n'.join(out) or '  рядом ничего не подписано'


def clock(path, lon):
    """Местное ли время: сверка EXIF с временем GPS и с долготой."""
    with Image.open(path) as im:
        x = im.getexif()
        ifd, g = x.get_ifd(0x8769), x.get_ifd(0x8825)
        try:
            t = datetime.strptime(str(ifd.get(36867))[:19], '%Y:%m:%d %H:%M:%S')
            h, m, s = (float(q) for q in g[7])
            off = (t - datetime.strptime(str(g[29])[:10], '%Y:%m:%d')).total_seconds() / 3600 - h - m / 60 - s / 3600
        except (KeyError, TypeError, ValueError):
            return ''
    return f'  ВРЕМЯ? часы идут по UTC{off:+.1f}, а по долготе ждём около {lon / 15:+.0f}' if abs(off - lon / 15) > 3 else ''


def cmd_places(a):
    album = opt(a.album)
    rows = read_index(album)
    nums = [int(x) for x in re.findall(r'\d+', a.numbers)] if a.numbers else [n for c in read_spec(album)['chapters'] for n in c['main']]
    bad = [n for n in nums if n not in rows]
    if bad:
        die(f'нет в index.csv: {bad}')

    def one(n):
        p = ll(rows[n])
        head = f"№{n} {rows[n]['datetime'][:16]}"
        if not p:
            return head + ' без координат'
        return f'{head} {p[0]:.5f},{p[1]:.5f}{clock(album / rows[n]["file"], p[1])}\n{near(p)}'
    if nums:
        with ThreadPoolExecutor(WORKERS) as ex:
            print('\n'.join(ex.map(one, nums)))


# ---------- печать ----------
def font(size, kind='text'):
    sup = '/System/Library/Fonts/Supplemental/'
    for f in {'text': (sup + 'Arial Unicode.ttf', '/Library/Fonts/Arial Unicode.ttf', 'arial.ttf', 'NotoSans-Regular.ttf', 'DejaVuSans.ttf'),
              'bold': (sup + 'Arial Bold.ttf', 'arialbd.ttf', 'NotoSans-Bold.ttf', 'DejaVuSans-Bold.ttf'),
              'title': (sup + 'Georgia.ttf', 'georgia.ttf', 'NotoSerif-Regular.ttf', 'DejaVuSerif.ttf')}[kind]:
        try:
            return ImageFont.truetype(f, size)
        except OSError:
            pass
    return ImageFont.load_default(size)


PAD, CAP = 38, 92  # поле 3 мм и место под две строки подписи


def photo_card(src, size, num, line1, line2):
    im = load(src, (max(size),) * 2)
    w, h = (min(size), max(size)) if im.height >= im.width else (max(size), min(size))
    k = min((w - 2 * PAD) / im.width, (h - 2 * PAD - CAP) / im.height)
    im = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
    card = Image.new('RGB', (w, h), 'white')
    x, y = (w - im.width) // 2, (h - im.height - CAP) // 2
    card.paste(im, (x, y))
    d = ImageDraw.Draw(card)
    for s in range(30, 21, -1):
        f, b = font(s), font(s, 'bold')
        nw = d.textlength(num, font=b) + 18
        tw = max(d.textlength(q, font=f) for q in (line1, line2))
        x = min(x, max(PAD, w - PAD - nw - tw))
        if x + nw + tw <= w - PAD:
            break
    else:
        return None
    y += im.height + 14
    d.text((x, y), num, font=b, fill=ACC)
    d.text((x + nw, y), line1, font=f, fill=(50, 58, 55))
    d.text((x + nw, y + 38), line2, font=f, fill=(50, 58, 55))
    return card


def map_card(album, key, m, size, title, sub, seq):
    w, h = min(size), max(size)
    card = Image.new('RGB', (w, h), 'white')
    d = ImageDraw.Draw(card)
    s = next(s for s in range(84, 30, -2) if d.textlength(title, font=font(s, 'title')) <= w - 2 * PAD or s == 32)
    mw = min(w - 2 * PAD, int((h - 2 * PAD - 180) * .8))
    mh = round(mw * 1.25)
    top = (h - mh - 165) // 2
    x0 = (w - mw) // 2
    d.text((x0, top), title, font=font(s, 'title'), fill=INK)
    d.text((x0, top + 106), sub, font=font(36), fill=SOFT)

    def paint(png, P, L, x, y, pw, ph, k):
        card.paste(Image.open(album / 'maps' / png).convert('RGB').resize((pw, ph), Image.LANCZOS), (x, y))
        for l in L:
            d.text((x + l['x'] * pw, y + l['y'] * ph), l['t'], font=font(round(11 * k), 'bold' if l['c'] else 'text'), anchor='mm',
                   fill=(38, 48, 45), stroke_width=round(1.6 * k), stroke_fill=(250, 250, 248))
        for g in P:
            cx, cy = x + g['x'] * pw, y + g['y'] * ph
            for r, col in ((8, 'white'), (6, ACC)):
                d.ellipse((cx - r * k, cy - r * k, cx + r * k, cy + r * k), fill=col)
            for i, n in enumerate(g['n']):
                a, b = cx + (g['dx'] + 30 * (i % g['cols'])) * k, cy + (g['dy'] + 24 * (i // g['cols'])) * k
                d.rectangle((a, b, a + 30 * k, b + 24 * k), fill=ACC)
                d.text((a + 15 * k, b + 12 * k), str(seq[n]), font=font(round(12 * k), 'bold'), anchor='mm', fill='white')
    y0, k = top + 165, mw / 456
    paint(f'{key}.png', m['p'], m['l'], x0, y0, mw, mh, k)
    if 'inset' in m:
        i = m['inset']
        f = i['fr']
        d.rectangle((x0 + f[0] * mw, y0 + f[1] * mh, x0 + (f[0] + f[2]) * mw, y0 + (f[1] + f[3]) * mh), outline=INK, width=4)
        iw, ih = round(.46 * mw), round(.46 * mh)
        a, b = (x0 if i['c'][1] == 'l' else x0 + mw - iw), (y0 if i['c'][0] == 't' else y0 + mh - ih)
        d.rectangle((a - 12, b - 12, a + iw + 12, b + ih + 12), fill='white', outline=SOFT, width=3)
        paint(f'{key}_in.png', i['p'], i['l'], a, b, iw, ih, k)
    return card


SHEETS = {'A4': (2480, 3508), 'A3': (3508, 4961), 'LETTER': (2550, 3300)}


def sheets(cards, size, sheet, icc, out):
    """Карточки по сетке на листах, бледный пунктир реза через весь лист."""
    W, H = SHEETS[sheet]
    a, b = min(size), max(size)
    cols, rw, cw, ch = max((((W - 70) // x, (H - 70) // y, x, y) for x, y in ((b, a), (a, b))), key=lambda t: t[0] * t[1])
    per = cols * rw
    if not per:
        die(f'карточка не помещается на {sheet}')
    X, Y, S = (W - cols * cw) // 2, (H - rw * ch) // 2, []
    for i in range(0, len(cards), per):
        s = Image.new('RGB', (W, H), 'white')
        d = ImageDraw.Draw(s)
        part = cards[i:i + per]
        for j, f in enumerate(part):
            im = Image.open(f).convert('RGB')
            if (im.width > im.height) != (cw > ch):
                im = im.transpose(Image.ROTATE_90)
            s.paste(im, (X + j % cols * cw, Y + j // cols * ch))
        for r in range(-(-len(part) // cols) + 1):
            for q in range(0, W, 44):
                d.line((q, Y + r * ch, q + 24, Y + r * ch), fill=(185,) * 3, width=2)
        for c in range(min(cols, len(part)) + 1):
            for q in range(0, H, 44):
                d.line((X + c * cw, q, X + c * cw, q + 24), fill=(185,) * 3, width=2)
        S.append(s)
    S[0].save(out, save_all=True, append_images=S[1:], resolution=DPI, quality=95, icc_profile=icc)
    return len(S), per


def contact(files, out, cols, cell):
    s = Image.new('RGB', (cols * cell[0], -(-len(files) // cols) * cell[1]), (110, 110, 110))
    for j, f in enumerate(files):
        im = Image.open(f)
        im.thumbnail((cell[0] - 10, cell[1] - 10))
        s.paste(im, (j % cols * cell[0] + 5, j // cols * cell[1] + 5))
    s.save(out, quality=88)


# ---------- сборка ----------
def read_spec(album):
    try:
        return json.loads((album / 'book.json').read_text(encoding='utf-8'))
    except FileNotFoundError:
        die(f'нет {album / "book.json"}')
    except json.JSONDecodeError as e:
        die(f'book.json: {e}')


def check_spec(album, spec, rows):
    err = [f'book.json: нет поля {k}' for k in ('title', 'target', 'chapters', 'address') if k not in spec]
    if err:
        die(*err)
    if spec.get('lang', 'ru') not in L10N:
        die(f'lang: есть только {", ".join(L10N)}')
    main = [n for c in spec['chapters'] for n in c['main']]
    spare = [n for c in spec['chapters'] for n in c.get('reserve', [])]
    for n, k in Counter(main + spare).items():
        if k > 1:
            err.append(f'№{n} встречается {k} раза')
        if n not in rows:
            err.append(f'№{n} нет в index.csv')
        elif not (album / rows[n]['file']).is_file():
            err.append(f"№{n}: нет исходного файла {rows[n]['file']}")
        if n in main and not spec['address'].get(str(n), '').strip():
            err.append(f'№{n}: нет адреса')
    if len(main) != spec['target']:
        err.append(f"основных {len(main)}, а target {spec['target']}")
    if main != sorted(main):
        err.append('основные идут не по порядку номеров; вернулись в город позже – сделай вторую главу')
    err += [f"глава «{c.get('place')}» без фото или без place" for c in spec['chapters'] if not c['main'] or not c.get('place')]
    if err:
        die(*err)
    return main, spare


def cmd_build(a):
    album = opt(a.album)
    rows, spec = read_index(album), read_spec(album)
    main, spare = check_spec(album, spec, rows)
    m = re.fullmatch(r'([\d.]+)[xх×]([\d.]+)(cm|см)?', a.card)
    if not m or a.sheet.upper() not in SHEETS:
        die('--card вида 5x7 (дюймы) или 10x15cm; --sheet: ' + ', '.join(SHEETS))
    size = tuple(round(float(x) * DPI / (2.54 if m[3] else 1)) for x in m.groups()[:2])
    lang = spec.get('lang', 'ru')
    t, x, warn = L10N[lang], TXT[lang], []
    seq = {n: i for i, n in enumerate(main, 1)}
    addr = {n: spec['address'][str(n)].strip() for n in main}

    def when(n):
        d, tm = rows[n]['datetime'].split()
        return dates([d], t) + (', ' + tm[:5] if rows[n]['date_source'] == 'exif' else '')

    def where(n):
        p = ll(rows[n])
        return f'GPS {p[0]:.5f}, {p[1]:.5f}' if p else ''
    with ThreadPoolExecutor(WORKERS) as ex:
        alts = dict(zip(main + spare, ex.map(lambda n: altitude(album / rows[n]['file']), main + spare)))
    known = [alts[n] for n in main if alts[n] is not None]
    climb = max(known) - min(known) if known else 0
    show_alt = spec.get('altitude', climb >= CLIMB)

    def high(n):
        return x['alt'].format(str(alts[n]).replace('-', '−')) if show_alt and alts[n] is not None else ''
    for d in ('img', 'maps', 'print'):
        (album / d).mkdir(exist_ok=True)
        for f in (album / d).iterdir():  # результат прошлой сборки
            if re.fullmatch({'img': r'\d{4}\.jpg', 'maps': r'\d\d(_in)?\.png', 'print': r'\d{3}_(map|photo)_\d+\.jpg'}[d], f.name):
                f.unlink()
    dim = {}

    def conv(n):
        im = load(album / rows[n]['file'], (2000, 2000))
        im.save(album / f'img/{n:04}.jpg', quality=88, optimize=True, progressive=True)
        dim[n] = im.size
    with ThreadPoolExecutor(WORKERS) as ex:
        list(ex.map(conv, main + spare))

    C = []
    for i, c in enumerate(spec['chapters'], 1):
        pts = {n: ll(rows[n]) for n in c['main'] if ll(rows[n])}
        mp = city_map(album, f'{i:02}', pts, c.get('map', {}), lang, warn) if pts and not a.no_maps else None
        country = c.get('country', '')
        sub = (country + ', ' if country and country != c['place'] else '') + dates([rows[n]['datetime'][:10] for n in c['main']], t)
        C.append(dict(c, key=f'{i:02}', map=mp, sub=sub, country='' if country == c['place'] else country))

    # книга
    def pins(P, L):
        s = ''.join(f'<span class="lb{" c" if l["c"] else ""}" style="left:{l["x"] * 100:.2f}%;top:{l["y"] * 100:.2f}%">{esc(l["t"])}</span>' for l in L)
        for g in P:
            at = f'left:{g["x"] * 100:.2f}%;top:{g["y"] * 100:.2f}%'
            s += (f'<i class="dot" style="{at}"></i><span class="chip" style="{at};margin:{g["dy"]}px 0 0 {g["dx"]}px;flex-wrap:wrap;'
                  f'width:{30 * g["cols"]}px;height:auto">' + ''.join(
                      f'<button data-go="p{n}" aria-label="{x["photo"]} {seq[n]}: {esc(addr[n])}" title="{esc(addr[n])}">{seq[n]}</button>' for n in g['n']) + '</span>')
        return s

    def mapbox(c):
        m, fr, ins = c['map'], '', ''
        if 'inset' in m:
            i = m['inset']
            fr = '<b class="fr" style="left:{:.2f}%;top:{:.2f}%;width:{:.2f}%;height:{:.2f}%"></b>'.format(*(q * 100 for q in i['fr']))
            ins = f'<div class="inset {i["c"]}"><img src="maps/{c["key"]}_in.png" alt="" loading="lazy">{pins(i["p"], i["l"])}</div>'
        return (f'<div class="map"><img src="maps/{c["key"]}.png" alt="{esc(c["place"])}, {x["map"]}" loading="lazy">'
                f'{fr}{pins(m["p"], m["l"])}{ins}</div>')
    pages, toc = [], ''
    for c in C:
        ns, k, name = c['main'], c['key'], esc(c['place'])
        head = f'<h2>{name}</h2><p class="sub">{esc(c["sub"])}</p>'
        li = ''.join(f'<li><button data-go="p{n}"><b>{seq[n]}</b><span>{esc(addr[n])}</span></button></li>' for n in ns)
        lst = f'<ol class="list{" long" if len(ns) > 8 else ""}">{li}</ol>'
        city = lambda i, body: f'<article class="page city" id="{i}-{k}" data-t="{name}">{body}</article>'
        even = len(ns) % 2 == 0
        if c['map']:
            first = 't' if even else 'm'
            if even:
                pages.append(city('t', head + lst))
            pages.append(f'<article class="page mp" id="m-{k}" data-t="{name}, {x["map"]}">{"" if even else f"<header>{head}</header>"}{mapbox(c)}</article>')
        else:
            first = 't'
            pages += [city('t', head), city('l', lst)] if even else [city('t', head + lst)]
        toc += f'<li><button data-go="{first}-{k}"><span>{name}</span><small>{esc(c["country"])}</small></button></li>'
        for n in ns:
            (w, h), ad = dim[n], esc(addr[n])
            meta = ', '.join(q for q in (when(n), where(n), high(n)) if q)
            pages.append(f'<article class="page pt" id="p{n}" data-t="{ad}"><figure><button class="ph" data-n="{seq[n]}" data-p="p{n}" data-m="{meta}" '
                         f'data-c="{ad}" aria-label="{x["photo"]} {seq[n]}: {ad}"><img src="img/{n:04}.jpg" width="{w}" height="{h}" alt="{ad}" loading="lazy">'
                         f'</button><figcaption><strong>{ad}</strong><span><b>{seq[n]}</b> {meta}</span></figcaption></figure></article>')
    title, span = esc(spec['title']), dates([rows[n]['datetime'][:10] for n in main], t)
    pages = [f'<article class="page cover" id="cover" data-t="{title}"><h1>{title}</h1><p>{span}</p></article>',
             f'<article class="page toc" id="toc" data-t="{x["toc"]}"><h2>{x["route"]}</h2><ol>{toc}</ol>'
             f'<p class="sub"><a href="list.html">{x["list"]}</a></p></article>'] + pages
    tpl = (Path(__file__).resolve().parent.parent / 'assets/book.html').read_text(encoding='utf-8')
    val = dict(LANG=lang, TITLE=title, NUM=t['num'], L_TOC=x['toc'], L_OF=x['of'], L_PREV=t['prev'], L_NEXT=t['next'], L_CLOSE=t['close'],
               L_VIEW=t['view'], PAGES='\n'.join(pages))
    (album / 'index.html').write_text(re.sub(r'__([A-Z_]+?)__', lambda q: val[q[1]], tpl), encoding='utf-8')

    # список с запасными
    def fig(n):
        lab = f'<b>{seq[n]}</b> {esc(addr[n])}' if n in seq else f'<b>{x["spare"]} {n}</b>'
        return f'<figure><a href="img/{n:04}.jpg"><img src="img/{n:04}.jpg" loading="lazy" alt=""></a><figcaption>{lab}<br>{', '.join(q for q in (when(n), high(n)) if q)}</figcaption></figure>'
    body = ''.join(f'<h2>{esc(c["place"])}</h2><div>{"".join(map(fig, c["main"]))}</div>' + (
        f'<h3>{t["spare"]}</h3><div class="s">{"".join(map(fig, c["reserve"]))}</div>' if c.get('reserve') else '') for c in C)
    hint = f'<p>{x["swap"].format(seq[main[0]], spare[0])}</p>' if spare else ''
    (album / 'list.html').write_text(
        f'<!DOCTYPE html><html lang="{lang}"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title>'
        '<style>body{margin:0 auto;max-width:1200px;padding:24px;font:15px/1.4 -apple-system,"Segoe UI",Roboto,sans-serif;color:#1d2422;background:#fbfbf9}'
        'div{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:20px}figure{margin:0}img{width:100%;height:230px;object-fit:contain;'
        'object-position:left bottom}b{color:#b4401a}h2{margin:48px 0 14px}h3{margin:24px 0 10px}.s img{height:150px}</style>'
        f'<h1>{title}</h1><p>{span}. <a href="index.html">←</a></p>{hint}{body}</html>', encoding='utf-8')
    with (album / 'selection.csv').open('w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f)
        w.writerow(['album_number', 'number', 'file', 'role', 'place', 'address', 'date', 'gps', 'altitude_m'])
        for c in C:
            for n in c['main'] + c.get('reserve', []):
                w.writerow([seq.get(n, ''), n, rows[n]['file'], 'main' if n in seq else 'reserve', c['place'], addr.get(n, ''), when(n), where(n)[4:],
                            '' if alts[n] is None else alts[n]])

    # печать
    icc = ImageCms.ImageCmsProfile(ImageCms.createProfile('sRGB')).tobytes()
    jobs = []
    for c in C:
        if c['map']:
            jobs.append(('map', c, None))
        jobs += [('photo', c, n) for n in c['main']]

    def card(j):
        i, (kind, c, n) = j
        im = (map_card(album, c['key'], c['map'], size, c['place'], c['sub'], seq) if kind == 'map' else
              photo_card(album / rows[n]['file'], size, str(seq[n]), addr[n], '    '.join(q for q in (when(n), where(n), high(n)) if q)))
        if im is None:
            return n
        f = album / f'print/{i:03}_{kind}_{c["key"] if kind == "map" else f"{seq[n]:02}"}.jpg'
        im.save(f, quality=95, subsampling=0, dpi=(DPI, DPI), icc_profile=icc)
        return f
    with ThreadPoolExecutor(WORKERS) as ex:
        cards = list(ex.map(card, enumerate(jobs, 1)))
    long = [n for n in cards if isinstance(n, int)]
    if long:
        die(*(f'№{n}: адрес не помещается под фото, сократи: {addr[n]}' for n in long))
    ims = [Image.open(f) for f in cards]
    ims[0].save(album / 'print_cards.pdf', save_all=True, append_images=ims[1:], resolution=DPI, quality=95)
    ns, per = sheets(cards, size, a.sheet.upper(), icc, album / f'print_{a.sheet.upper()}.pdf')

    # проверка
    out, err = (album / 'index.html').read_text(encoding='utf-8'), []
    if [int(n) for n in re.findall(r'class="page pt" id="p(\d+)"', out)] != main or len(pages) % 2:
        err.append('состав книги не совпал с book.json')
    dots = Counter(int(n) for n in re.findall(r'<button data-go="p(\d+)" aria-label', out))
    if not a.no_maps and dots != Counter(n for n in main if ll(rows[n])):
        err.append('точки на картах не совпали с фото')
    refs = set(re.findall(r'(?:src|href)="([^"#]+)"', out + (album / 'list.html').read_text(encoding='utf-8')))
    err += [f'нет файла {r}' for r in refs if not (album / r).is_file()]
    for n in main + spare:
        with Image.open(album / f'img/{n:04}.jpg') as im:
            if max(im.size) > 2000 or len(im.getexif()):
                err.append(f'img/{n:04}.jpg: размер или EXIF')
    if any(sorted(i.size) != sorted(size) for i in ims):
        err.append('размер карточек')
    if err:
        die(*err)
    tmp = Path(tempfile.mkdtemp(prefix='photo-album-check-'))
    mc, pc = ([f for f, j in zip(cards, jobs) if j[0] == k] for k in ('map', 'photo'))
    print(f'OK: фото {len(main)}, запасных {len(spare)}, карт {len(mc)}, страниц {len(pages)}')
    print(f'Печать: карточек {len(cards)}, по {per} на лист, листов {ns}, файл {album / f"print_{a.sheet.upper()}.pdf"}')
    for c in C:
        q = c.get('quota')
        print(f"  {c['place']}: {len(c['main'])}" + (f' (квота {q})  ОТКЛОНЕНИЕ' if q not in (None, len(c['main'])) else ''))
    if known:
        print(f"Высота: {min(known)}–{max(known)} м, перепад {climb} м, в подписях {'есть' if show_alt else 'нет'}")
    for w in warn:
        print('ВНИМАНИЕ:', w)
    blind = [seq[n] for n in main if not ll(rows[n])]
    if blind:
        print('Без координат, на карте нет:', blind)
    print('Посмотри:')
    for name, fs, cols, cell in (('maps', mc, 4, (480, 670)), ('cards', pc, 5, (400, 400))):
        step = cols * (2 if name == 'maps' else 3)
        for i in range(0, len(fs), step):
            contact(fs[i:i + step], tmp / f'{name}_{i // step + 1}.jpg', cols, cell)
            print(' ', tmp / f'{name}_{i // step + 1}.jpg')
    print(album / 'index.html')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = p.add_subparsers(required=True)
    q = s.add_parser('stops')
    q.add_argument('album')
    q.add_argument('--km', type=float, default=50)
    q.set_defaults(f=cmd_stops)
    q = s.add_parser('places')
    q.add_argument('album')
    q.add_argument('--numbers')
    q.set_defaults(f=cmd_places)
    q = s.add_parser('build')
    q.add_argument('album')
    q.add_argument('--card', default='5x7', help='5x7 в дюймах или 10x15cm')
    q.add_argument('--sheet', default='A4')
    q.add_argument('--no-maps', action='store_true')
    q.set_defaults(f=cmd_build)
    a = p.parse_args()
    a.f(a)
