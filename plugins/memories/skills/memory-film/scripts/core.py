"""Общее: папка проекта, список клипов, ffmpeg, шрифт."""
import json, os, platform, shutil, subprocess, sys
from pathlib import Path
MAC = platform.system() == 'Darwin'; FPS = 30; SR = 48000
def die(s): sys.exit('ОШИБКА: ' + s)
def run(cmd, data=None):
    p = subprocess.run([str(c) for c in cmd], input=data, capture_output=True)
    if p.returncode: raise RuntimeError(' '.join(map(str, cmd))[:900] + '\n' + p.stderr.decode(errors='replace')[-1500:])
    return p.stdout
def ff(*a, data=None): return run(['ffmpeg', '-nostdin', '-y', '-v', 'error', *a], data)
def need_ffmpeg():
    """FFMPEG_DIR - папка с рабочими ffmpeg и ffprobe, если системные сломаны или без нужных фильтров."""
    if os.environ.get('FFMPEG_DIR'): os.environ['PATH'] = os.environ['FFMPEG_DIR'] + os.pathsep + os.environ['PATH']
    for t in ('ffmpeg', 'ffprobe'):
        if not shutil.which(t): die(f'нет {t}. Нужен ffmpeg 6+ с zscale, libx264')
        p = subprocess.run([t, '-hide_banner', '-version'], capture_output=True, text=True)
        if p.returncode: die(f'{t} не запускается: {p.stderr.strip()[:200]}. Укажи рабочую папку в FFMPEG_DIR')
    have = subprocess.run(['ffmpeg', '-hide_banner', '-filters'], capture_output=True, text=True).stdout
    miss = [f for f in ('zscale', 'tonemap', 'afftdn', 'gblur', 'freezedetect') if f' {f} ' not in have]
    if miss: die('в ffmpeg нет фильтров: ' + ', '.join(miss))
class Film:
    def __init__(s, root):
        s.root = Path(root).resolve(); s.work = s.root/'work'
        if not (s.root/'clips.json').exists(): die(f'в {s.root} нет clips.json, сначала index')
        s.clips = {c['n']: c for c in json.loads((s.root/'clips.json').read_text())}
        p = s.root/'project.json'; s.conf = {'size': [1920, 1080], 'lang': 'ru', 'exclude': [], **(json.loads(p.read_text()) if p.exists() else {})}; s.exclude = set(s.conf['exclude'])
        for d in ('proxy', 'wav', 'sheets', 'cache', 'review'): (s.work/d).mkdir(parents=True, exist_ok=True)
    def save_conf(s): (s.root/'project.json').write_text(json.dumps(s.conf, ensure_ascii=False, indent=1))
    def proxy(s, n): return s.work/f'proxy/{n:04d}.mp4'
    def wav(s, n): return s.work/f'wav/{n:04d}.wav'
    def use(s): return [n for n in s.clips if n not in s.exclude]
    def clip(s, n):
        if n not in s.clips: die(f'нет клипа {n}')
        if n in s.exclude: die(f'клип {n} исключён как личный')
        return s.clips[n]
    def edit(s):
        if not (s.root/'edit.json').exists(): die('нет edit.json, сначала plan')
        return json.loads((s.root/'edit.json').read_text())
def to709(c):
    """Фильтр приведения цвета исходника к SDR bt709; HDR (HLG/PQ) проходит через tonemap."""
    if c.get('hdr'): return 'zscale=transfer=linear:npl=203,format=gbrpf32le,zscale=primaries=709,tonemap=hable:desat=0,zscale=transfer=709:matrix=709:range=limited,format=yuv420p,'
    return ''
CS = 'matrix=709:range=limited:primaries=709:transfer=709'
def ev(x): return max(2, int(round(x/2))*2)
FONTS = ['/System/Library/Fonts/Avenir Next.ttc', '/System/Library/Fonts/HelveticaNeue.ttc', '/System/Library/Fonts/Supplemental/Arial Bold.ttf',
         '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', '/usr/share/fonts/dejavu-sans-fonts/DejaVuSans-Bold.ttf', '/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf', 'C:/Windows/Fonts/arialbd.ttf']
def font(size, text='Й', path=None):
    """Жирный шрифт, в котором есть все буквы надписи: в части начертаний нет кириллицы, и вместо букв выходят квадратики."""
    from PIL import ImageFont
    for p in ([path] if path else []) + FONTS:
        if not os.path.exists(p): continue
        order = []
        for i in range(24):
            try: f = ImageFont.truetype(p, 40, index=i)
            except OSError: break
            order.append(('Bold' != f.getname()[1], i))
        for _, i in sorted(order):
            f = ImageFont.truetype(p, 40, index=i); box = bytes(f.getmask('\U0010fffe')); size_box = f.getmask('\U0010fffe').size
            if all(c.isspace() or (f.getmask(c).size, bytes(f.getmask(c))) != (size_box, box) for c in text): return ImageFont.truetype(p, size, index=i)
    die(f'не нашёл шрифт с буквами «{text}», задай "font" в project.json')
