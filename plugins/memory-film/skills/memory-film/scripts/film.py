# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy>=2", "pillow>=10"]
# ///
"""Фильм-воспоминание из личных видео. ПРОЕКТ - рабочая папка, оригиналы только читаются.

index    ПРОЕКТ ИСТОЧНИК... [--recursive]     пронумеровать клипы по времени -> clips.json
proxies  ПРОЕКТ                               лёгкие копии и звук
sheets   ПРОЕКТ                               обзорные листы всех клипов
dense    ПРОЕКТ ИМЯ ШАГ 12 14:3-9.5 ...       частый лист по клипам или отрезкам
loud     ПРОЕКТ                               громкость по секундам
exclude  ПРОЕКТ 12 14                         личное: убрать из работы и стереть копии
demo     ПРОЕКТ [ТЕМА ...]                    послушать музыкальные темы
plan     ПРОЕКТ                               plan.py -> edit.json с проверкой
render   ПРОЕКТ draft|final [ГЛАВА ...]       рендер; без глав собирает и весь фильм
review   ПРОЕКТ draft|final [ГЛАВА ...]       листы по планам
audit    ПРОЕКТ draft|final                   громкость голоса и музыки по планам
verify   ПРОЕКТ [ФАЙЛ]                        сквозная проверка готового фильма
cover    ПРОЕКТ 28@3.8 [...] --title T        обложка из кадра или мозаика
embed    ПРОЕКТ ФИЛЬМ.mp4 ОБЛОЖКА.jpg         вшить обложку без пересжатия
"""
import argparse, sys
from pathlib import Path
sys.dont_write_bytecode = True; sys.path.insert(0, str(Path(__file__).parent))
from core import *
def main():
    P = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); sub = P.add_subparsers(dest='cmd', required=True)
    def cmd(n, *a, **k):
        p = sub.add_parser(n); p.add_argument('project')
        for x in a: p.add_argument(x[0], **x[1])
        return p
    many = dict(nargs='*'); mode = ('mode', dict(choices=['draft', 'final']))
    cmd('index', ('source', dict(nargs='+')), ('--recursive', dict(action='store_true'))); [cmd(n) for n in ('proxies', 'sheets', 'loud', 'plan')]
    cmd('dense', ('name', {}), ('step', dict(type=float)), ('clips', dict(nargs='+'))); cmd('exclude', ('clips', dict(nargs='+', type=int))); cmd('demo', ('themes', many))
    cmd('render', mode, ('chapters', many)); cmd('review', mode, ('chapters', many)); cmd('audit', mode); cmd('verify', ('file', dict(nargs='?')))
    cmd('cover', ('frames', dict(nargs='+')), ('--title', dict(required=True)), ('--sub', {}), ('--pos', dict(default='tr', choices=[a+b for a in 'tmb' for b in 'lcr'])), ('--out', dict(default='cover.jpg'))); cmd('embed', ('film', {}), ('jpg', {}))
    a = P.parse_args(); need_ffmpeg()
    if a.cmd == 'index': import look; return look.index(a.source, a.project, a.recursive)
    F = Film(a.project)
    if a.cmd in ('proxies', 'sheets', 'loud'): import look; return getattr(look, a.cmd)(F)
    if a.cmd == 'dense': import look; return look.dense(F, a.name, a.step, a.clips)
    if a.cmd == 'exclude': import look; return look.exclude(F, a.clips)
    if a.cmd == 'plan': import plan; return plan.build(F)
    if a.cmd == 'demo':
        import themes, engine; d = F.root/'demo'; d.mkdir(exist_ok=True)
        for t in a.themes or ['open', 'beach', 'evening']: engine.save(str(d/f'{t}.wav'), themes.compose(t, [('intro', 8), ('build', 8), ('full', 32), ('bed', 8), ('full', 16), ('end', 8)])); print(d/f'{t}.wav')
        return
    if a.cmd == 'render':
        from render import Render
        E = F.edit(); bad = set(a.chapters)-{c['id'] for c in E['chapters']}
        if bad: die(f'нет глав {bad}')
        R = Render(F, a.mode); [R.chapter(c) for c in E['chapters'] if not a.chapters or c['id'] in a.chapters]
        if all((R.out/f"{c['id']}_v.mp4").exists() for c in E['chapters']): R.film(E)
        return
    if a.cmd in ('review', 'audit', 'verify'):
        import check
        if a.cmd == 'review': return check.review(F, a.mode, a.chapters)
        if a.cmd == 'audit': return check.audit(F, a.mode)
        sys.exit(0 if check.verify(F, a.file) else 1)
    import cover
    if a.cmd == 'cover': return cover.make(F, a.frames, a.title, a.sub, a.pos, a.out)
    cover.embed(a.film, a.jpg)
if __name__ == '__main__': main()
