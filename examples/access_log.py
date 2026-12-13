"""Web server access logs in the Apache/Nginx "combined" format:

    127.0.0.1 - frank [10/Oct/2000:13:55:36 -0700] "GET /a.gif HTTP/1.0" 200 2326 "-" "Mozilla/5.0"

Each line becomes a ``LogEntry``; ``summarize`` counts status codes and paths.

Run it: ``python examples/access_log.py < access.log``
"""

from __future__ import annotations

import sys
from collections import Counter
from dataclasses import dataclass
from datetime import datetime

from pyparsec import Left, Parser, char, regex, seq

sp = char(" ")
token = regex(r"\S+", expected="field")
dash_or = regex(r"\S+", expected="field").map(lambda s: None if s == "-" else s)
timestamp = regex(r"\[([^\]]+)\]", group=1, expected="[timestamp]").map(
    lambda s: datetime.strptime(s, "%d/%b/%Y:%H:%M:%S %z")
)
quoted = regex(r'"((?:[^"\\]|\\.)*)"', group=1, expected="quoted field").map(
    lambda s: s.replace('\\"', '"').replace("\\\\", "\\")
)
request = regex(r'"([A-Z]+) (\S+) (HTTP/[0-9.]+)"', expected="request line")
status = regex(r"[1-5][0-9]{2}", expected="status code").map(int)
size = regex(r"[0-9]+|-", expected="size").map(lambda s: 0 if s == "-" else int(s))


@dataclass(frozen=True)
class LogEntry:
    host: str
    ident: str | None
    user: str | None
    time: datetime
    method: str
    path: str
    protocol: str
    status: int
    size: int
    referer: str | None
    agent: str | None


def _request_parts(raw: str) -> tuple[str, str, str]:
    method, path, protocol = raw.strip('"').split(" ")
    return method, path, protocol


def _entry(  # noqa: PLR0917
    host: str,
    ident: str | None,
    user: str | None,
    time: datetime,
    req: tuple[str, str, str],
    status: int,
    size: int,
    referer: str | None,
    agent: str | None,
) -> LogEntry:
    return LogEntry(host, ident, user, time, *req, status, size, referer, agent)


def _dash(s: str) -> str | None:
    return None if s == "-" else s


line: Parser[LogEntry] = seq(
    token.skip(sp),
    dash_or.skip(sp),
    dash_or.skip(sp),
    timestamp.skip(sp),
    request.map(_request_parts).skip(sp),
    status.skip(sp),
    size,
    sp.then(quoted).map(_dash).optional(None),
    sp.then(quoted).map(_dash).optional(None),
).starmap(_entry)


def parse_line(text: str) -> LogEntry:
    return line.parse_all(text.rstrip("\r\n"))


def summarize(lines: list[str]) -> tuple[Counter[int], Counter[str], list[tuple[int, str]]]:
    """Status counts, path counts, and (line number, error) for lines that did not parse."""
    statuses: Counter[int] = Counter()
    paths: Counter[str] = Counter()
    bad: list[tuple[int, str]] = []
    for no, text in enumerate(lines, 1):
        if not text.strip():
            continue
        res = line.parse(text.rstrip("\r\n"))
        if isinstance(res, Left):
            bad.append((no, res.errmsg))
            continue
        entry = res.value
        statuses[entry.status] += 1
        paths[entry.path] += 1
    return statuses, paths, bad


if __name__ == "__main__":
    st, pa, errors = summarize(sys.stdin.read().splitlines())
    print("statuses:", dict(st))
    print("top paths:", pa.most_common(5))
    for no, msg in errors:
        print(f"line {no}: {msg}")
