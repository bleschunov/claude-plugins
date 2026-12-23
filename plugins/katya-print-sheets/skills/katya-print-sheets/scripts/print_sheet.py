# /// script
# requires-python = ">=3.10"
# dependencies = ["pillow", "reportlab"]
# ///
"""Раскладывает картинки по листам для печати.

    uv run print_sheet.py РЕЖИМ ВЫХОД.pdf фото1 фото2 ... [--crop] [--repeat]

Режимы: f44 (24 ячейки 70x37 мм), 3x5 и любая сетка КОЛОНКИxРЯДЫ, a4 (фото на лист), a6 (открытка в край).
--crop обрезает фото по ячейке, --repeat заполняет пустые ячейки случайными повторами.
"""
import hashlib, io, random, sys
from PIL import Image, ImageCms, ImageOps
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

flags = {a for a in sys.argv[1:] if a.startswith('--')}
args = [a for a in sys.argv[1:] if not a.startswith('--')]
if len(args) < 3 or flags - {'--crop', '--repeat'}:
    sys.exit(__doc__)
mode, out, *paths = args
crop = '--crop' in flags or mode == 'a6'

def load(p):
    im = Image.open(p)
    icc = im.info.get('icc_profile')
    im = ImageOps.exif_transpose(im)
    if im.mode in ('RGBA', 'LA', 'P'):            # прозрачность на белый, у GIF первый кадр
        im = im.convert('RGBA')
        im = Image.alpha_composite(Image.new('RGBA', im.size, 'white'), im)
    elif icc and im.mode in ('RGB', 'CMYK'):      # цвета айфона привести к sRGB
        try:
            im = ImageCms.profileToProfile(im, ImageCms.ImageCmsProfile(io.BytesIO(icc)),
                                           ImageCms.createProfile('sRGB'), outputMode='RGB')
        except ImageCms.PyCMSError:
            pass
    return im.convert('RGB')

# лист, колонки, ряды, поля листа, зазор, отступ внутри ячейки (мм)
if mode == 'f44':
    page, cols, rows, mx, my, gap, pad = (210, 297), 3, 8, 0, 0.5, 0, 1
elif mode == 'a4':
    page, cols, rows, mx, my, gap, pad = (210, 297), 1, 1, 0, 0, 0, 5
elif mode == 'a6':
    page, cols, rows, mx, my, gap, pad = (105, 148), 1, 1, 0, 0, 0, 0
else:
    cols, rows = map(int, mode.lower().split('x'))
    page, mx, my, gap, pad = (210, 297), 10, 10, 4, 0

seen = {}
for n, p in enumerate(paths, 1):
    h = hashlib.md5(open(p, 'rb').read()).hexdigest()
    if h in seen:
        print(f'повтор: фото {n} совпадает с фото {seen[h]}')
    seen.setdefault(h, n)

per = cols * rows
items = [(p, n) for n, p in enumerate(paths, 1)]
empty = -len(items) % per
if empty and '--repeat' in flags:
    pool = random.sample(items, len(items))
    items += [pool[i % len(pool)] for i in range(empty)]
    empty = 0

c = canvas.Canvas(out)
small = set()
for start in range(0, len(items), per):
    ims = [(load(p), n) for p, n in items[start:start + per]]
    W, H = page
    if per == 1 and ims[0][0].width > ims[0][0].height:
        W, H = H, W
    c.setPageSize((W * mm, H * mm))
    cw = (W - 2 * mx - gap * (cols - 1)) / cols
    ch = (H - 2 * my - gap * (rows - 1)) / rows
    w, h = cw - 2 * pad, ch - 2 * pad
    for i, (im, n) in enumerate(ims):
        r, k = divmod(i, cols)
        if im.width != im.height and (im.width > im.height) != (w > h):
            im = im.rotate(90, expand=True)
        if crop:
            wide = im.width * h > im.height * w
            size = (round(im.height * w / h), im.height) if wide else (im.width, round(im.width * h / w))
            im = ImageOps.fit(im, size)
        s = min(w / im.width, h / im.height)
        iw, ih = im.width * s, im.height * s
        if 25.4 / s < 150 and n not in small:
            small.add(n)
            print(f'мелкое: фото {n}, около {25.4 / s:.0f} dpi')
        im.thumbnail((round(max(iw, ih) / 25.4 * 300),) * 2)
        x = mx + k * (cw + gap) + (cw - iw) / 2
        y = H - my - r * (ch + gap) - (ch + ih) / 2
        c.drawImage(ImageReader(im), x * mm, y * mm, iw * mm, ih * mm)
    c.showPage()
c.save()
print(f'{out}: листов {-(-len(items) // per)}, пустых ячеек {empty}')
