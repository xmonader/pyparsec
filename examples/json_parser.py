"""A complete JSON parser (RFC 8259) built from pyparsec combinators.

Run it: ``python examples/json_parser.py '{"a": [1, 2.5, true, null]}'``
"""

from __future__ import annotations

import sys
from typing import Any

from pyparsec import Forward, Parser, chars, enclosed, lexeme, number, regex, sep_by, spaces, symbol

JSON = Any

_ESCAPES = {'"': '"', "\\": "\\", "/": "/", "b": "\b", "f": "\f", "n": "\n", "r": "\r", "t": "\t"}


def _unescape(body: str) -> str:
    out: list[str] = []
    i = 0
    while i < len(body):
        c = body[i]
        if c != "\\":
            out.append(c)
            i += 1
            continue
        kind = body[i + 1]
        if kind == "u":
            code = int(body[i + 2 : i + 6], 16)
            i += 6
            # Join a UTF-16 surrogate pair into one character.
            if 0xD800 <= code < 0xDC00 and body.startswith("\\u", i):
                low = int(body[i + 2 : i + 6], 16)
                if 0xDC00 <= low < 0xE000:
                    code = 0x10000 + ((code - 0xD800) << 10) + (low - 0xDC00)
                    i += 6
            out.append(chr(code))
        else:
            out.append(_ESCAPES[kind])
            i += 2
    return "".join(out)


string_literal: Parser[str] = lexeme(
    regex(r'"((?:[^"\\\x00-\x1f]|\\["\\/bfnrt]|\\u[0-9a-fA-F]{4})*)"', group=1, expected="string")
).map(_unescape)

value: Forward[JSON] = Forward()

member = string_literal.skip(symbol(":")).bind(lambda k: value.map(lambda v: (k, v)))
obj: Parser[dict[str, JSON]] = enclosed(symbol("{"), sep_by(symbol(","), member), symbol("}")).map(dict)
array: Parser[list[JSON]] = enclosed(symbol("["), sep_by(symbol(","), value), symbol("]"))

value.define(
    (
        obj
        | array
        | string_literal
        | lexeme(number)
        | lexeme(chars("true")).result(True)
        | lexeme(chars("false")).result(False)
        | lexeme(chars("null")).result(None)
    ).label("JSON value")
)

json_document: Parser[JSON] = spaces.then(value)


def loads(text: str) -> JSON:
    """Parse a JSON document, raising ``pyparsec.ParseError`` on bad input."""
    return json_document.parse_all(text)


if __name__ == "__main__":
    print(loads(sys.argv[1] if len(sys.argv) > 1 else sys.stdin.read()))
