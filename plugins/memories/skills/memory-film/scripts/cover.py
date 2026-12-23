"""Обложка из кадра оригинала или мозаика, вшивание обложки в mp4."""
from PIL import Image, ImageDraw, ImageFilter
from core import *
def frame(F, spec):
    """«клип@секунда[:rot=2,fx=.5,fy=.4,z=1]» -> (картинка, параметры)"""
    head, _, opt = spec.partition(':'); n, t = head.split('@'); c = F.clip(int(n)); o = {k: float(v) for k, v in (x.split('=') for x in opt.split(',') if x)}; p = F.work/f'cache/f{int(n):04d}_{float(t):.2f}_full{int(o.get("rot", 0))}.png'
    if not p.exists(): ff('-ss', t, '-i', c['path'], '-frames:v', '1', '-vf', (f"transpose={int(o['rot'])}," if o.get('rot') else '')+to709(c)+'zscale=matrix=gbr:range=full:primaries=709:transfer=709,format=gbrp', p)
    return Image.open(p).convert('RGB'), o
def fit(im, o, w, h):
    a = w/h; cw, ch = (im.width, im.width/a) if im.width/im.height < a else (im.height*a, im.height); cw /= o.get('z', 1); ch /= o.get('z', 1); x, y = (im.width-cw)*o.get('fx', .5), (im.height-ch)*o.get('fy', .4)
    return im.resize((w, h), Image.LANCZOS, box=(x, y, x+cw, y+ch))
def make(F, specs, title, sub, pos, out, size=None):
    W, H = size or F.conf['size']; im = Image.new('RGB', (W, H), 'white')
    if len(specs) == 1: im = fit(*frame(F, specs[0]), W, H)
    else:
        cols = next(c for c in range(1, 9) if c*c >= len(specs)); rows = -(-len(specs)//cols); g = max(4, W//200); h = (H-g*(rows-1))//rows
        for r in range(rows):
            row = specs[r*cols:(r+1)*cols]; w = (W-g*(len(row)-1))/len(row)
            for i, s in enumerate(row): x = round(i*(w+g)); im.paste(fit(*frame(F, s), round(i*(w+g)+w)-x, h), (x, r*(h+g)))
    s = int(H*.2); f = font(s, title, F.conf.get('font'))
    while f.getlength(title) > W*.9: s = int(s*.94); f = font(s, title, F.conf.get('font'))
    f2 = font(max(20, int(s*.3)), sub or title, F.conf.get('font')); m = int(H*.07); hh = s*(1.1+(.45 if sub else 0)); y = {'t': m, 'm': (H-hh)/2, 'b': H-m-hh}[pos[0]]; x, an = {'l': (m, 'la'), 'c': (W/2, 'ma'), 'r': (W-m, 'ra')}[pos[1]]
    sh = Image.new('L', im.size, 0)
    def put(d, fill): d.text((x, y), title, font=f, fill=fill, anchor=an); sub and d.text((x, y+s*1.2), sub, font=f2, fill=fill, anchor=an)
    put(ImageDraw.Draw(sh), 255); sh = sh.filter(ImageFilter.GaussianBlur(H/42)).point(lambda v: min(255, int(v*1.2))); im = Image.composite(Image.new('RGB', im.size), im, sh); put(ImageDraw.Draw(im), 'white')
    p = F.root/'covers'/out; p.parent.mkdir(exist_ok=True); im.save(p, quality=94, subsampling=0); print(p)
def embed(film, jpg):
    """Обложка внутрь mp4 без пересжатия; файл заменяется, только если видео и звук совпали бит в бит."""
    film = Path(film); t = film.with_suffix('.cover.mp4'); h = lambda p: ff('-i', p, '-map', '0:v:0', '-map', '0:a:0', '-c', 'copy', '-f', 'streamhash', '-hash', 'md5', '-')
    ff('-i', film, '-i', jpg, '-map', '0:v:0', '-map', '0:a:0', '-map', '1:v', '-c', 'copy', '-disposition:v:1', 'attached_pic', '-movflags', '+faststart', t)
    if h(film) != h(t): t.unlink(); die('потоки не совпали, файл не тронут')
    t.replace(film); print('обложка внутри', film)
