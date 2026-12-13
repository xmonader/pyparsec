"""Cron schedules: five fields with ``*``, lists, ranges, steps and names
(``*/15 9-17 * * mon-fri``), plus the ``@daily``-style shortcuts.

``next_run(schedule, after)`` finds the next matching minute.

Run it: ``python examples/cron.py "*/15 9-17 * * mon-fri"``
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from datetime import datetime, timedelta

from pyparsec import Parser, char, chars, choice, fail, pure, regex, seq, spaces

MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
DAYS = ["sun", "mon", "tue", "wed", "thu", "fri", "sat"]


@dataclass(frozen=True)
class Schedule:
    minutes: frozenset[int]
    hours: frozenset[int]
    days: frozenset[int]
    months: frozenset[int]
    weekdays: frozenset[int]  # 0 = Sunday

    def matches(self, t: datetime) -> bool:
        return (
            t.minute in self.minutes
            and t.hour in self.hours
            and t.day in self.days
            and t.month in self.months
            and (t.isoweekday() % 7) in self.weekdays
        )


def field(
    name: str, lo: int, hi: int, names: list[str] | None = None, first: int = 0
) -> Parser[frozenset[int]]:
    """One cron field over ``lo..hi``; ``names`` are matched case-insensitively."""
    number = (
        regex(r"[0-9]+", expected=f"{name} {lo}-{hi}")
        .map(int)
        .filter(lambda n: lo <= n <= hi, f"{name} {lo}-{hi}")
    )
    value = number
    if names:
        named = choice([chars(n, ignore_case=True).result(i + first) for i, n in enumerate(names)])
        value = named | number
    star = char("*").result((lo, hi))
    span = seq(value, char("-").then(value).optional(None)).bind(
        lambda t: (
            fail(f"{name} range runs backwards")
            if t[1] is not None and t[1] < t[0]
            else pure((t[0], t[1] if t[1] is not None else t[0]))
        )
    )
    step = char("/").then(regex(r"[1-9][0-9]*", expected="step").map(int))

    def expand(bounds: tuple[int, int], s: int | None) -> frozenset[int]:
        a, b = bounds
        if s is not None and a == b:
            b = hi  # "5/10" means "from 5 to the end, every 10"
        return frozenset(range(a, b + 1, s or 1))

    item = seq(star | span, step.optional(None)).starmap(expand)
    return item.sep_by1(char(",")).map(lambda sets: frozenset().union(*sets)).label(name)


weekday_field = field("weekday", 0, 7, DAYS).map(lambda s: frozenset(0 if d == 7 else d for d in s))
fields: Parser[Schedule] = seq(
    field("minute", 0, 59).skip(spaces),
    field("hour", 0, 23).skip(spaces),
    field("day", 1, 31).skip(spaces),
    field("month", 1, 12, MONTHS, first=1).skip(spaces),
    weekday_field,
).starmap(Schedule)

SHORTCUTS = {
    "@yearly": "0 0 1 1 *",
    "@annually": "0 0 1 1 *",
    "@monthly": "0 0 1 * *",
    "@weekly": "0 0 * * 0",
    "@daily": "0 0 * * *",
    "@midnight": "0 0 * * *",
    "@hourly": "0 * * * *",
}
shortcut: Parser[Schedule] = choice([chars(k).result(fields.parse_all(v)) for k, v in SHORTCUTS.items()])
cron: Parser[Schedule] = spaces.then(shortcut | fields).skip(spaces)


def parse_cron(text: str) -> Schedule:
    return cron.parse_all(text)


def next_run(schedule: Schedule, after: datetime) -> datetime:
    """The first minute strictly after ``after`` that the schedule matches."""
    t = after.replace(second=0, microsecond=0) + timedelta(minutes=1)
    for _ in range(60 * 24 * 366 * 5):
        if schedule.matches(t):
            return t
        t += timedelta(minutes=1)
    raise ValueError("schedule never runs")


if __name__ == "__main__":
    s = parse_cron(sys.argv[1] if len(sys.argv) > 1 else "*/15 9-17 * * mon-fri")
    t = datetime(2026, 12, 13, 18, 45)
    for _ in range(3):
        t = next_run(s, t)
        print(t)
