"""Semantic versions (https://semver.org) and npm-style version ranges.

``parse_version("1.2.3-rc.1+build.5")`` gives a ``Version`` that sorts by the
semver precedence rules, and ``satisfies("1.4.0", "^1.2 || >=2.0.0 <3")`` checks
a version against a range.

Run it: ``python examples/semver.py 1.4.0 "^1.2.0"``
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import total_ordering

from pyparsec import Parser, char, chars, choice, regex, seq, spaces, symbol

numeric = regex(r"0|[1-9][0-9]*", expected="number").map(int)
ident = regex(r"[0-9A-Za-z-]+", expected="identifier")


def _pre_part(s: str) -> int | str:
    return int(s) if s.isdigit() and (s == "0" or not s.startswith("0")) else s


@total_ordering
@dataclass(frozen=True)
class Version:
    major: int
    minor: int
    patch: int
    pre: tuple[int | str, ...] = ()
    build: tuple[str, ...] = field(default=(), compare=False)

    def _key(self) -> tuple[object, ...]:
        # A version without a pre-release sorts after the same version with one;
        # numeric identifiers sort before alphanumeric ones.
        pre = tuple((0, p, "") if isinstance(p, int) else (1, 0, p) for p in self.pre)
        return (self.major, self.minor, self.patch, not self.pre, pre)

    def __lt__(self, other: object) -> bool:
        if not isinstance(other, Version):
            return NotImplemented
        return self._key() < other._key()

    def __str__(self) -> str:
        out = f"{self.major}.{self.minor}.{self.patch}"
        if self.pre:
            out += "-" + ".".join(map(str, self.pre))
        if self.build:
            out += "+" + ".".join(self.build)
        return out


pre_release = char("-").then(ident.sep_by1(char("."))).map(lambda ps: tuple(map(_pre_part, ps)))
build_meta = char("+").then(ident.sep_by1(char("."))).map(tuple)

version: Parser[Version] = seq(
    numeric,
    char(".").then(numeric),
    char(".").then(numeric),
    pre_release.optional(()),
    build_meta.optional(()),
).starmap(Version)

# --- ranges -----------------------------------------------------------------

Check = Callable[[Version], bool]

# A partial version: "1", "1.2", "1.2.3" or with x/* wildcards.
wild = (char("x") | char("X") | char("*")).result(None)
part = numeric | wild
partial: Parser[tuple[int | None, int | None, int | None]] = seq(
    part, (char(".").then(part)).optional(None), (char(".").then(part)).optional(None)
)


def _floor(p: tuple[int | None, int | None, int | None]) -> Version:
    return Version(p[0] or 0, p[1] or 0, p[2] or 0)


def _caret(p: tuple[int | None, int | None, int | None]) -> Check:
    lo = _floor(p)
    major, minor, _ = p
    if major:
        hi = Version(major + 1, 0, 0)
    elif minor:
        hi = Version(0, minor + 1, 0)
    elif minor is None:
        hi = Version(1, 0, 0)
    else:
        hi = Version(0, 0, (p[2] or 0) + 1)
    return lambda v: lo <= v < hi


def _tilde(p: tuple[int | None, int | None, int | None]) -> Check:
    lo = _floor(p)
    hi = Version(lo.major + 1, 0, 0) if p[1] is None else Version(lo.major, lo.minor + 1, 0)
    return lambda v: lo <= v < hi


def _exact(p: tuple[int | None, int | None, int | None]) -> Check:
    if None not in p:
        target = _floor(p)
        return lambda v: v == target
    return _tilde(p) if p[0] is not None else (lambda v: True)


def _cmp(op: str) -> Callable[[Version], Check]:
    ops: dict[str, Callable[[Version, Version], bool]] = {
        ">=": lambda v, t: v >= t,
        "<=": lambda v, t: v <= t,
        ">": lambda v, t: v > t,
        "<": lambda v, t: v < t,
        "=": lambda v, t: v == t,
    }
    f = ops[op]
    return lambda target: lambda v: f(v, target)


comparison: Parser[Check] = choice(
    [
        seq(chars(op), spaces.then(version)).map(lambda t: _cmp(t[0])(t[1]))
        for op in (">=", "<=", ">", "<", "=")
    ]
)
caret = char("^").then(partial).map(_caret)
tilde = char("~").then(partial).map(_tilde)
exact = partial.map(_exact)
comparator: Parser[Check] = (comparison | caret | tilde | exact).skip(spaces).label("version range")


def _all(checks: list[Check]) -> Check:
    return lambda v: all(c(v) for c in checks)


def _any(checks: list[Check]) -> Check:
    return lambda v: any(c(v) for c in checks)


conjunction: Parser[Check] = comparator.many1().map(_all)
version_range: Parser[Check] = spaces.then(conjunction.sep_by1(symbol("||"))).map(_any)


def parse_version(text: str) -> Version:
    return version.parse_all(text)


def satisfies(v: str, rng: str) -> bool:
    """Does version ``v`` fall in range ``rng`` (``^1.2``, ``~1.4``, ``>=1 <2``, ``a || b``)?"""
    return version_range.parse_all(rng)(parse_version(v))


if __name__ == "__main__":
    v, r = (sys.argv[1], sys.argv[2]) if len(sys.argv) > 2 else ("1.4.0", "^1.2.0")
    print(f"{v} satisfies {r!r}: {satisfies(v, r)}")
