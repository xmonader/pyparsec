"""A ``.env`` file parser: ``KEY=value`` lines, ``export`` prefixes, comments,
single quotes (literal), double quotes (with escapes) and ``${VAR}`` expansion.

Run it: ``python examples/dotenv.py < .env``
"""

from __future__ import annotations

import re
import sys
from collections.abc import Mapping

from pyparsec import Parser, char, chars, quoted_string, regex, seq, skip_many

blank = regex(r"[ \t]*")
comment = regex(r"[ \t]*(?:#[^\n]*)?", expected="comment")
newline = regex(r"\r?\n", expected="newline")
empty_line = comment.then(newline)

name = regex(r"[A-Za-z_][A-Za-z0-9_]*", expected="variable name")
single = regex(r"'([^']*)'", group=1, expected="'single-quoted value'")
double = quoted_string('"').map(lambda s: ("expand", s))
bare = regex(r"[^#\r\n]*", expected="value").map(str.rstrip)

value: Parser[tuple[str, str]] = (
    single.map(lambda s: ("literal", s)) | double | bare.map(lambda s: ("expand", s))
)

assignment: Parser[tuple[str, tuple[str, str]]] = seq(
    blank.then(chars("export ").optional()).then(blank).then(name),
    blank.then(char("=")).then(blank).then(value).skip(comment),
)

dotenv: Parser[list[tuple[str, tuple[str, str]]]] = skip_many(empty_line).then(
    assignment.skip(newline.optional()).skip(skip_many(empty_line)).many()
)

_VAR = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}|\$([A-Za-z_][A-Za-z0-9_]*)")


def load(text: str, environ: Mapping[str, str] | None = None) -> dict[str, str]:
    """Parse ``text`` and expand ``$VAR``/``${VAR}`` from earlier keys, then ``environ``."""
    env: dict[str, str] = {}
    outer = environ or {}
    for key, (kind, raw) in dotenv.parse_all(text):
        expanded = raw
        if kind == "expand":
            expanded = _VAR.sub(lambda m: env.get(m[1] or m[2], outer.get(m[1] or m[2], "")), raw)
        env[key] = expanded
    return env


if __name__ == "__main__":
    for k, v in load(sys.stdin.read()).items():
        print(f"{k}={v!r}")
