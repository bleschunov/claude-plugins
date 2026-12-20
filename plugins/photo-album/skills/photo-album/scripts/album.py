# /// script
# requires-python = ">=3.10"
# dependencies = ["pillow>=10", "pillow-heif>=0.16"]
# ///
"""Фотоальбом из одиночных фото.

index  SRC... [--out ALBUM]         пронумеровать фото, записать index.csv, собрать листы 3×3
sheet  ALBUM --numbers 1,5,9        собрать листы 2×2 из выбранных номеров
build  ALBUM                        собрать страницу по album.json и проверить её
"""
import argparse, csv, html, io, json, os, re, sys, tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from PIL import Image, ImageCms, ImageDraw, ImageFilter, ImageFont, ImageOps, ImageStat
import pillow_heif

pillow_heif.register_heif_opener()
Image.MAX_IMAGE_PIXELS = 400_000_000  # панорамы
EXT = {'.jpg', '.jpeg', '.png', '.heic', '.heif', '.webp', '.tif', '.tiff'}
FIELDS = ['number', 'datetime', 'date_source', 'lat', 'lon', 'width', 'height', 'sharpness', 'series', 'file']
WORKERS = 4  # источник часто на USB-диске
L10N = {
    'ru': dict(num='№ ', spare='Запасные', view='Просмотр фото', close='Закрыть', prev='Предыдущее', next='Следующее',
               months='января февраля марта апреля мая июня июля августа сентября октября ноября декабря'.split(), dfirst=True),
    'en': dict(num='#', spare='Alternates', view='Photo viewer', close='Close', prev='Previous', next='Next',
               months='January February March April May June July August September October November December'.split(), dfirst=False),
}


def die(*errors):
    sys.exit('\n'.join('ОШИБКА: ' + e for e in errors))


# ---------- чтение фото ----------
def taken_at(path, exif):
    ifd = exif.get_ifd(0x8769)
    for raw in (ifd.get(36867), ifd.get(36868), exif.get(306)):
        try:
            return datetime.strptime(str(raw).strip('\x00 ')[:19], '%Y:%m:%d %H:%M:%S'), 'exif'
        except ValueError:
            pass
    m = re.search(r'(20\d\d)[-_.]?(\d\d)[-_.]?(\d\d)(?:\D{1,4}(\d\d)[-_.:]?(\d\d)[-_.:]?(\d\d)?)?', path.stem)
    if m:
        try:
            return datetime(*(int(x or 0) for x in m.groups())), 'filename'
        except ValueError:
            pass
    return datetime.fromtimestamp(path.stat().st_mtime).replace(microsecond=0), 'mtime'


def gps(exif):
    g = exif.get_ifd(0x8825)
    try:
        def deg(v, ref):
            d = float(v[0]) + float(v[1]) / 60 + float(v[2]) / 3600
            return round(-d if ref in ('S', 'W') else d, 6)
        return deg(g[2], g[1]), deg(g[4], g[3])
    except (KeyError, TypeError, ValueError, ZeroDivisionError, IndexError):
        return '', ''


def load(path, box):
    """Уменьшенная копия с правильной ориентацией; оригинал только читается."""
    with Image.open(path) as im:
        im.draft('RGB', (box[0] * 2, box[1] * 2))
        im = ImageOps.exif_transpose(im)
        icc = im.info.get('icc_profile')
        if im.mode in ('RGBA', 'LA', 'P'):
            im = im.convert('RGBA')
            im = Image.alpha_composite(Image.new('RGBA', im.size, 'white'), im)
        im = im.convert('RGB')
    im.thumbnail(box, Image.LANCZOS)
    if icc:
        try:
            im = ImageCms.profileToProfile(im, ImageCms.ImageCmsProfile(io.BytesIO(icc)),
                                           ImageCms.createProfile('sRGB'), outputMode='RGB')
        except ImageCms.PyCMSError:
            pass
    clean = Image.new('RGB', im.size)
    clean.paste(im)
    return clean


def probe(path):
    try:
        with Image.open(path) as im:
            exif = im.getexif()
            w, h = im.size
            # HEIF отдаёт уже повёрнутое изображение
            if im.format not in ('HEIF', 'AVIF') and exif.get(274, 1) in (5, 6, 7, 8):
                w, h = h, w
            dt, src = taken_at(path, exif)
            lat, lon = gps(exif)
        small = load(path, (512, 512))
        g = small.convert('L')
        px = small.resize((64, 64)).convert('HSV').tobytes()
        hist = Counter((h // 32 if s > 50 else 9, s // 86, v // 64) for h, s, v in zip(px[::3], px[1::3], px[2::3]))
        sharp = ImageStat.Stat(g.filter(ImageFilter.FIND_EDGES).crop((2, 2, g.width - 2, g.height - 2))).var[0]
        return dict(path=path, dt=dt, datetime=dt.strftime('%Y-%m-%d %H:%M:%S'), date_source=src, lat=lat, lon=lon,
                    width=w, height=h, sharpness=round(sharp), hist=hist)
    except Exception as e:
        return dict(path=path, error=f'{type(e).__name__}: {e}')


def same_series(a, b):
    """Снято с разницей до минуты и совпадает по цветам на 70% (порог подобран на реальной поездке)."""
    return (b['dt'] - a['dt']).total_seconds() <= 60 and (a['hist'] & b['hist']).total() >= 0.70 * 64 * 64


def read_index(album):
    f = album / 'index.csv'
    if not f.is_file():
        die(f'нет {f}, сначала запусти index')
    return {int(r['number']): r for r in csv.DictReader(f.open(encoding='utf-8-sig'))}


# ---------- листы ----------
def make_sheets(album, rows, numbers, grid, tag, notes=None):
    out = Path(tempfile.mkdtemp(prefix=f'photo-album-{tag}-'))
    W, H = 1920, 1440
    cw, ch, top = W // grid, H // grid, 34
    font = ImageFont.load_default(22)
    pages = [numbers[i:i + grid * grid] for i in range(0, len(numbers), grid * grid)]

    def page(k):
        canvas = Image.new('RGB', (W, H), (24, 24, 24))
        d = ImageDraw.Draw(canvas)
        for j, n in enumerate(pages[k]):
            r = rows[n]
            x, y = j % grid * cw, j // grid * ch
            label = f"#{n}  {'~' if r['date_source'] == 'mtime' else ''}{r['datetime'][:16]}{(notes or {}).get(n, '')}"
            d.text((x + 8, y + 5), label, font=font, fill='white')
            im = load(album / r['file'], (cw - 12, ch - top - 6))
            canvas.paste(im, (x + (cw - im.width) // 2, y + top))
        f = out / f'{tag}_{k + 1:03}.jpg'
        canvas.save(f, quality=88)
        return f
    with ThreadPoolExecutor(WORKERS) as ex:
        files = list(ex.map(page, range(len(pages))))
    print(f'Листы ({len(files)}):')
    for f, p in zip(files, pages):
        print(f'{f}  №{p[0]}–{p[-1]}')


def cmd_index(a):
    srcs = [Path(s).expanduser().resolve() for s in a.src]
    missing = [str(s) for s in srcs if not s.exists()]
    if missing:
        die('не найдено: ' + ', '.join(missing))
    base = srcs[0] if srcs[0].is_dir() else srcs[0].parent
    album = Path(a.out).expanduser().resolve() if a.out else base / 'album'
    if (album / 'index.csv').exists():
        rows = read_index(album)
        print(f'index.csv уже есть ({len(rows)} фото), номера сохранены. Новые фото не добавлялись.')
    else:
        found = set()
        for s in srcs:
            for p in ([s] if s.is_file() else s.rglob('*') if a.recursive else s.iterdir()):
                if p.is_file() and not p.name.startswith('.') and p.suffix.lower() in EXT and not p.is_relative_to(album):
                    found.add(p)
        if not found:
            die('фото не найдены (поддерживаются ' + ' '.join(sorted(EXT)) + '); подпапки читаются с --recursive')
        with ThreadPoolExecutor(WORKERS) as ex:
            info = list(ex.map(probe, sorted(found)))
        for x in info:
            if 'error' in x:
                print(f"ПРОПУЩЕНО {x['path'].name}: {x['error']}")
        info = sorted((x for x in info if 'error' not in x), key=lambda x: (x['dt'], x['path'].name))
        if not info:
            die('ни одно фото не открылось')
        series, prev = 0, None
        for n, x in enumerate(info, 1):
            near = prev is not None and same_series(prev, x)
            series += not near
            x.update(number=n, series=series, file=os.path.relpath(x['path'], album))
            prev = x
        album.mkdir(parents=True, exist_ok=True)
        with (album / 'index.csv').open('w', newline='', encoding='utf-8-sig') as f:
            w = csv.DictWriter(f, FIELDS, extrasaction='ignore')
            w.writeheader()
            w.writerows(info)
        rows = read_index(album)
    print('Альбом:', album)
    groups = {}
    for n, r in rows.items():
        groups.setdefault(r['series'], []).append(n)
    per_day = Counter(r['datetime'][:10] for r in rows.values())
    s_day = Counter(rows[g[0]]['datetime'][:10] for g in groups.values())
    print(f'Фото: {len(rows)}, сюжетов: {len(groups)}')
    for d in sorted(per_day):
        print(f'  {d}: фото {per_day[d]}, сюжетов {s_day[d]}')
    src = Counter(r['date_source'] for r in rows.values())
    if src['filename'] or src['mtime']:
        print(f"Дата не из EXIF: по имени файла {src['filename']}, по дате изменения {src['mtime']} (на листах «~», ненадёжно)")
    numbers, notes = list(rows), {}
    if a.collapse:
        numbers = []
        for g in groups.values():
            best = max(g, key=lambda n: int(rows[n]['sharpness']))
            numbers.append(best)
            if len(g) > 1:
                notes[best] = f'  серия {g[0]}-{g[-1]}'
    make_sheets(album, rows, numbers, 3, 'all', notes)


def cmd_sheet(a):
    album = Path(a.album).expanduser().resolve()
    rows = read_index(album)
    numbers = [int(x) for x in re.findall(r'\d+', a.numbers)]
    bad = [n for n in numbers if n not in rows]
    if bad or not numbers:
        die(f'нет в index.csv: {bad}')
    make_sheets(album, rows, numbers, 2, 'final')


# ---------- страница ----------
def dates(days, t, year=True):
    ds = [datetime.strptime(d, '%Y-%m-%d') for d in (min(days), max(days))]
    a, b = ds
    m = t['months']

    def one(d, y):
        s = f'{d.day} {m[d.month - 1]}' if t['dfirst'] else f'{m[d.month - 1]} {d.day}'
        return s + ((' ' if t['dfirst'] else ', ') + str(d.year) if y else '')
    if a == b:
        return one(a, year)
    if a.year == b.year and a.month == b.month:
        s = f'{a.day}–{b.day} {m[a.month - 1]}' if t['dfirst'] else f'{m[a.month - 1]} {a.day}–{b.day}'
        return s + ((' ' if t['dfirst'] else ', ') + str(a.year) if year else '')
    return f'{one(a, year and a.year != b.year)} – {one(b, year)}'


def layout(nums, size):
    """Вертикальные кадры встают в пару с соседом, горизонтальные идут во всю ширину."""
    rows, i, r = [], 0, {n: size[n][0] / size[n][1] for n in nums}
    while i < len(nums):
        pair = nums[i:i + 2]
        if len(pair) == 2 and min(r[n] for n in pair) < 1 and max(r[n] for n in pair) < 1.6:
            rows.append(pair)
            i += 2
        else:
            rows.append(nums[i:i + 1])
            i += 1
    return rows


def cmd_build(a):
    album = Path(a.album).expanduser().resolve()
    rows = read_index(album)
    try:
        spec = json.loads((album / 'album.json').read_text(encoding='utf-8'))
    except FileNotFoundError:
        die(f'нет {album / "album.json"}')
    except json.JSONDecodeError as e:
        die(f'album.json: {e}')
    err = [f'album.json: нет поля {k}' for k in ('title', 'target', 'chapters', 'photos') if k not in spec]
    if err:
        die(*err)
    lang = spec.get('lang', 'ru')
    if lang not in L10N:
        die(f'lang: есть только {", ".join(L10N)}')
    t, chapters = L10N[lang], spec['chapters']
    photos = {int(k): v for k, v in spec['photos'].items()}
    main = [n for c in chapters for n in c['main']]
    spare = [n for c in chapters for n in c.get('reserve', [])]
    for n, k in Counter(main + spare).items():
        if k > 1:
            err.append(f'№{n} встречается {k} раза')
        if n not in rows:
            err.append(f'№{n} нет в index.csv')
        elif not (album / rows[n]['file']).is_file():
            err.append(f"№{n}: нет исходного файла {rows[n]['file']}")
        if not all(str(photos.get(n, {}).get(k2, '')).strip() for k2 in ('caption', 'why')):
            err.append(f'№{n}: нужны caption и why')
    if len(main) != spec['target']:
        err.append(f"основных {len(main)}, а target {spec['target']}")
    seen = set()
    for c in chapters:
        for n in c['main'] + c.get('reserve', []):
            if n in rows and rows[n]['datetime'][:10] not in c['days']:
                err.append(f"№{n} снят {rows[n]['datetime'][:10]}, а глава про {c['days']}")
        if seen & set(c['days']):
            err.append(f"день повторяется в главах: {c['days']}")
        seen |= set(c['days'])
        if len(c.get('reserve', [])) > 2:
            err.append(f"в главе «{c['title']}» больше 2 запасных")
    if main != sorted(main):
        err.append('основные фото идут не в хронологическом порядке номеров')
    if err:
        die(*err)

    img = album / 'img'
    img.mkdir(exist_ok=True)
    size = {}

    def conv(n):
        im = load(album / rows[n]['file'], (2000, 2000))
        im.save(img / f'{n:04}.jpg', quality=88, optimize=True, progressive=True)
        size[n] = im.size
    with ThreadPoolExecutor(WORKERS) as ex:
        list(ex.map(conv, main + spare))
    for f in img.glob('*.jpg'):  # копии от прошлой сборки
        if re.fullmatch(r'\d{4}\.jpg', f.name) and int(f.stem) not in size:
            f.unlink()

    def fig(n, role, solo=False):
        w, h = size[n]
        cap, why = (html.escape(photos[n][k]) for k in ('caption', 'why'))
        d, tm = rows[n]['datetime'].split()
        shown = dates([d], t) + ('' if rows[n]['date_source'] == 'mtime' else ', ' + tm[:5])
        cls = ' class="solo"' if solo and w < h else ''
        return (f'<figure{cls} style="--r:{w / h:.4f}"><a href="img/{n:04}.jpg" data-n="{n}" data-role="{role}">'
                f'<img src="img/{n:04}.jpg" width="{w}" height="{h}" loading="lazy" alt="{cap}"></a>\n'
                f'<figcaption><p class="m"><b>{t["num"]}{n}</b> <time datetime="{d}T{tm}">{shown}</time></p>'
                f'<p class="c">{cap}</p><p class="w">{why}</p></figcaption></figure>')
    body = ''
    for c in chapters:
        body += f'<section><header><p>{dates(c["days"], t, False)}</p><h2>{html.escape(c["title"])}</h2></header>\n'
        for r in layout(c['main'], size):
            body += f'<div class="row">{"".join(fig(n, "main", len(r) == 1) for n in r)}</div>\n'
        if c.get('reserve'):
            body += (f'<details><summary>{t["spare"]}: {", ".join(t["num"] + str(n) for n in c["reserve"])}</summary>'
                     f'<div class="row spare">{"".join(fig(n, "reserve") for n in c["reserve"])}</div></details>')
        body += '</section>\n'
    page = (Path(__file__).resolve().parent.parent / 'assets/page.html').read_text(encoding='utf-8')
    sub = {'LANG': lang, 'TITLE': html.escape(spec['title']), 'DATES': dates([d for c in chapters for d in c['days']], t),
           'NUM': t['num'], 'L_VIEW': t['view'], 'L_CLOSE': t['close'], 'L_PREV': t['prev'], 'L_NEXT': t['next'], 'BODY': body}
    page = re.sub(r'__([A-Z_]+?)__', lambda m: sub[m[1]], page)
    (album / 'index.html').write_text(page, encoding='utf-8')
    with (album / 'selection.csv').open('w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f)
        w.writerow(['number', 'file', 'date', 'role', 'caption'])
        for n in sorted(main + spare):
            w.writerow([n, Path(rows[n]['file']).name, rows[n]['datetime'][:10], 'main' if n in main else 'reserve',
                        photos[n]['caption']])

    # проверка записанного результата
    out = (album / 'index.html').read_text(encoding='utf-8')
    tags = re.findall(r'data-n="(\d+)" data-role="(\w+)"', out)
    refs = set(re.findall(r'(?:src|href)="([^"]+)"', out))
    if [int(n) for n, r in tags if r == 'main'] != main or len(tags) != len(main + spare):
        err.append('состав страницы не совпал с album.json')
    err += [f'нет файла {x}' for x in refs if not (album / x).is_file()]
    for x in refs:
        with Image.open(album / x) as im:
            if max(im.size) > 2000 or len(im.getexif()):
                err.append(f'{x}: размер или EXIF')
    if err:
        die(*err)
    print(f'OK: основных {len(main)}, запасных {len(spare)}, повторов нет, все файлы на месте')
    for c in chapters:
        q = c.get('quota')
        print(f"  {dates(c['days'], t, False)}: {len(c['main'])}" + (f' (квота {q})  ОТКЛОНЕНИЕ' if q not in (None, len(c['main'])) else ''))
    print(album / 'index.html')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = p.add_subparsers(required=True)
    q = s.add_parser('index')
    q.add_argument('src', nargs='+')
    q.add_argument('--out')
    q.add_argument('--recursive', action='store_true', help='читать подпапки')
    q.add_argument('--collapse', action='store_true', help='показывать один самый резкий кадр из серии')
    q.set_defaults(f=cmd_index)
    q = s.add_parser('sheet')
    q.add_argument('album')
    q.add_argument('--numbers', required=True)
    q.set_defaults(f=cmd_sheet)
    q = s.add_parser('build')
    q.add_argument('album')
    q.set_defaults(f=cmd_build)
    a = p.parse_args()
    a.f(a)
