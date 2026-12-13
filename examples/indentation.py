"""Indentation-sensitive syntax: a YAML-like outline of mappings, lists and
scalars where nesting is shown only by indentation.

    server:
      host: example.com
      ports:
        - 80
        - 443
    debug: false

The trick is ``bind``: read the indentation of the next line, then build the
parser for a block at exactly that depth. Lines that are indented
inconsistently are reported at their position.

Run it: ``python examples/indentation.py < outline.yml``
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from typing import Any

from pyparsec import Parser, char, eof, lookahead, many, pure, regex, seq, skip_many

Value = Any  # str | int | float | bool | None | list[Value] | dict[str, Value]

blank_lines = skip_many(regex(r"[ \t]*(?:#[^\n]*)?\n")).hidden()
newline = (char("\n") | eof.result("")).skip(blank_lines).label("end of line")
indent_here: Parser[int] = lookahead(regex(r" *")).map(len)
key = regex(r"[A-Za-z0-9_][\w .-]*?(?=\s*:(?:\s|$))", expected="key")


def scalar(text: str) -> Value:
    text = text.strip()
    if text in ("true", "false"):
        return text == "true"
    if text in ("null", "~", ""):
        return None
    for conv in (int, float):
        try:
            return conv(text)
        except ValueError:
            pass
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "'\"":
        return text[1:-1]
    return text


inline_value = regex(r"[^\n#]*[^\s#]|", expected="value").map(scalar).skip(regex(r"[ \t]*(?:#[^\n]*)?"))


def nested(parent: int) -> Parser[Value]:
    """A block indented deeper than ``parent``, or ``None`` if the next line is not."""
    return indent_here.bind(lambda n: block(n) if n > parent else pure(None))


def at(n: int, item: Callable[[int], Parser[Any]]) -> Parser[Any]:
    """An item that starts at exactly ``n`` spaces."""
    return regex(r" *").filter(lambda s: len(s) == n, f"indentation of {n} spaces").then(item(n))


def list_item(n: int) -> Parser[Value]:
    return regex(r"- ?").then(
        # "- key: value" starts a mapping inside the list, indented past the dash
        lookahead(key.then(char(":"))).then(indent_after_dash(n)) | inline_value.skip(newline)
    )


def indent_after_dash(n: int) -> Parser[Value]:
    inner = n + 2
    first = mapping_entry(inner)
    rest = many(at(inner, mapping_entry))
    return seq(first, rest).starmap(lambda f, r: dict([f, *r]))


def mapping_entry(n: int) -> Parser[tuple[str, Value]]:
    value = newline.then(nested(n)) | char(" ").then(inline_value).skip(newline)
    return seq(key.skip(regex(r"[ \t]*:")), value)


def block(n: int) -> Parser[Value]:
    seq_block = many(at(n, list_item)).filter(bool, "list item")
    map_block = many(at(n, mapping_entry)).filter(bool, "mapping entry").map(dict)
    return seq_block | map_block


document: Parser[Value] = blank_lines.then(block(0) | eof.result(None))


def load(text: str) -> Value:
    if not text.endswith("\n"):
        text += "\n"
    return document.parse_all(text)


if __name__ == "__main__":
    import json

    print(json.dumps(load(sys.stdin.read()), indent=2))
