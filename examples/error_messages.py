"""Getting good error messages: labels, hidden whitespace, validation with
``filter``, custom messages with ``fail``, and collecting every error in a
file instead of stopping at the first.

Run it: ``python examples/error_messages.py``
"""

from __future__ import annotations

from dataclasses import dataclass

from pyparsec import (
    Left,
    ParseError,
    Parser,
    Right,
    char,
    eof,
    fail,
    integer,
    lexeme,
    many,
    pure,
    regex,
    seq,
    spaces,
    symbol,
)


def summary(p: Parser[object], text: str) -> str:
    res = p.parse(text)
    return res.errmsg if isinstance(res, Left) else repr(res.value)


# Without labels the user sees the regexes:
raw = seq(regex(r"[A-Za-z_]\w*"), regex(r"\s*=\s*"), regex(r"[0-9]+"))
# With labels they see what you mean:
name = regex(r"[A-Za-z_]\w*").label("variable name")
equals = regex(r"\s*=\s*").label("'='")
number = regex(r"[0-9]+").label("number")
labelled = seq(name, equals, number)

# Whitespace parsers that are not hidden show up in every message.
noisy = seq(char("("), many(char(" ")), char(")"))
quiet = seq(char("("), spaces, char(")"))  # `spaces` is hidden

# filter() validates a value and fails where the token started.
port = integer.filter(lambda n: 0 < n < 65536, "port 1-65535")


# fail() gives a free-text message; use it with bind for checks that need context.
def check_range(lo_hi: tuple[int, int]) -> Parser[tuple[int, int]]:
    lo, hi = lo_hi
    return pure(lo_hi) if lo <= hi else fail(f"range {lo}-{hi} runs backwards")


int_range = seq(integer, char("-").then(integer)).bind(check_range)


@dataclass(frozen=True)
class Problem:
    line: int
    column: int
    message: str


assignment = seq(lexeme(name), symbol("=").then(integer)).skip(spaces).skip(eof)


def check_file(text: str) -> tuple[dict[str, int], list[Problem]]:
    """Parse each line on its own so one mistake does not hide the rest."""
    values: dict[str, int] = {}
    problems: list[Problem] = []
    for lineno, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        res = assignment.parse(line)
        if isinstance(res, Right):
            key, val = res.value
            values[key] = val
        else:
            err: ParseError = res.error
            problems.append(Problem(lineno, err.column, err.summary.split(": ", 1)[1]))
    return values, problems


if __name__ == "__main__":
    print("raw:     ", summary(raw, "x = ?"))
    print("labelled:", summary(labelled, "x = ?"))
    print("noisy:   ", summary(noisy, "( x"))
    print("quiet:   ", summary(quiet, "( x"))
    print("filter:  ", summary(port, "99999"))
    print("fail:    ", summary(int_range, "9-3"))
    print()
    vals, probs = check_file("a = 1\nb = two\n# comment\nc = 3\nd 4\n")
    print(vals)
    for p in probs:
        print(f"line {p.line}, column {p.column}: {p.message}")
