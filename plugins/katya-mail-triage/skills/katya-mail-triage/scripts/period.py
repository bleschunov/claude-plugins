# /// script
# requires-python = ">=3.10"
# dependencies = ["tzdata"]
# ///
"""За какие дни разбирать почту: в понедельник пятница, суббота и воскресенье, в остальные дни вчера.

    uv run period.py                        # от сегодняшней даты
    uv run period.py 2026-12-28             # как если бы сегодня было 28 декабря
    uv run period.py 2026-12-18 2026-12-20  # явный период, оба дня включительно
"""
import sys
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

TZ = ZoneInfo('Europe/Belgrade')
DAYS = ['пн', 'вт', 'ср', 'чт', 'пт', 'сб', 'вс']
MONTHS = ['января', 'февраля', 'марта', 'апреля', 'мая', 'июня', 'июля',
          'августа', 'сентября', 'октября', 'ноября', 'декабря']


def name(d, month=True):
    return f'{DAYS[d.weekday()]} {d.day}' + (f' {MONTHS[d.month - 1]}' if month else '')


def stamp(d):
    return int(datetime.combine(d, time(), TZ).timestamp())


args = [date.fromisoformat(a) for a in sys.argv[1:]]
if len(args) == 2:
    first, last = args
    if last < first:
        sys.exit('конец периода раньше начала')
else:
    today = args[0] if args else datetime.now(TZ).date()
    last = today - timedelta(days=1)
    first = today - timedelta(days=3 if today.weekday() == 0 else 1)

title = name(last) if first == last else f'{name(first, first.month != last.month)} – {name(last)}'
print(f'период: {title}')
print(f'тема: Сводка почты: {title}')
print(f'запрос: after:{stamp(first)} before:{stamp(last + timedelta(days=1))}')
