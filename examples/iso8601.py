"""ISO 8601 dates, times, date-times with offsets, and durations like ``P1DT2H30M``.

Values come back as ``datetime`` objects. Calendar errors such as February 30th
are reported at the date's position, like syntax errors.

Run it: ``python examples/iso8601.py 2026-12-13T18:45:39+02:00``
"""

from __future__ import annotations

import calendar
import sys
from datetime import date, datetime, time, timedelta, timezone

from pyparsec import Parser, char, regex, seq


def _digits(n: int, what: str) -> Parser[int]:
    return regex(rf"[0-9]{{{n}}}", expected=what).map(int)


year = _digits(4, "year")
month = _digits(2, "month").filter(lambda m: 1 <= m <= 12, "month 01-12")
day = _digits(2, "day")
hour = _digits(2, "hour").filter(lambda h: h <= 23, "hour 00-23")
minute = _digits(2, "minute").filter(lambda m: m <= 59, "minute 00-59")
second = _digits(2, "second").filter(lambda s: s <= 59, "second 00-59")
fraction = regex(r"[.,]([0-9]{1,6})[0-9]*", group=1, expected="fraction").map(lambda f: int(f.ljust(6, "0")))


def _real_date(ymd: tuple[int, int, int]) -> bool:
    y, m, d = ymd
    return 1 <= d <= calendar.monthrange(y, m)[1]


calendar_date: Parser[date] = (
    seq(year, char("-").then(month), char("-").then(day))
    .filter(_real_date, "a real calendar date")
    .starmap(date)
)

time_of_day: Parser[time] = seq(
    hour,
    char(":").then(minute),
    char(":").then(second).optional(0),
    fraction.optional(0),
).starmap(time)


def _offset(sign: str, h: int, m: int) -> timezone:
    return timezone((1 if sign == "+" else -1) * timedelta(hours=h, minutes=m))


offset: Parser[timezone] = char("Z").result(timezone.utc) | seq(
    regex(r"[+-]", expected="'+' or '-'"), hour, char(":").optional().then(minute)
).starmap(_offset)

date_time: Parser[datetime] = seq(
    calendar_date,
    regex(r"[Tt ]", expected="'T'").then(time_of_day),
    offset.optional(None),
).starmap(lambda d, t, tz: datetime.combine(d, t, tzinfo=tz))


def _unit(letter: str) -> Parser[float]:
    amount = regex(r"[0-9]+(?:[.,][0-9]+)?", expected="number").map(lambda s: float(s.replace(",", ".")))
    return amount.skip(char(letter))


# PnW nD T nH nM nS, every part optional, but at least one present.
time_part = (
    char("T")
    .then(seq(_unit("H").optional(0.0), _unit("M").optional(0.0), _unit("S").optional(0.0)).spanned())
    .filter(lambda s: s.end > s.start, "hours, minutes or seconds")
    .map(lambda s: s.value)
)
duration: Parser[timedelta] = (
    char("P")
    .then(
        seq(_unit("W").optional(0.0), _unit("D").optional(0.0), time_part.optional((0.0, 0.0, 0.0))).spanned()
    )
    .filter(lambda s: s.end > s.start, "duration values")
    .map(lambda s: s.value)
    .starmap(lambda w, d, hms: timedelta(weeks=w, days=d, hours=hms[0], minutes=hms[1], seconds=hms[2]))
)


def parse_date(text: str) -> date:
    return calendar_date.parse_all(text)


def parse_datetime(text: str) -> datetime:
    return date_time.parse_all(text)


def parse_duration(text: str) -> timedelta:
    return duration.parse_all(text)


if __name__ == "__main__":
    arg = sys.argv[1] if len(sys.argv) > 1 else "2026-12-13T18:45:39+02:00"
    print(repr(parse_duration(arg) if arg.startswith("P") else parse_datetime(arg)))
