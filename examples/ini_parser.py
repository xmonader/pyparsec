"""An INI file parser written with ``@generate`` (do-notation style)."""

from __future__ import annotations

import sys
from collections.abc import Generator
from typing import Any

from pyparsec import Parser, char, generate, many, none_of, regex, skip_many

line_space = skip_many(char(" ") | char("\t"))
newline = regex(r"\r?\n", expected="newline")
blank_or_comment = regex(r"[ \t]*(?:[;#][^\n]*)?\r?\n", expected="blank line")
name = regex(r"[A-Za-z0-9_.\-]+", expected="name")
rest_of_line = many(none_of("\r\n")).join().map(str.strip)


@generate
def section_header() -> Generator[Parser[Any], Any, str]:
    yield char("[")
    title: str = yield name
    yield char("]")
    yield line_space
    yield newline
    return title


@generate
def entry() -> Generator[Parser[Any], Any, tuple[str, str]]:
    key: str = yield name
    yield line_space
    yield char("=")
    yield line_space
    value: str = yield rest_of_line
    yield newline
    return (key, value)


entries = many(skip_many(blank_or_comment).then(entry))


@generate
def section() -> Generator[Parser[Any], Any, tuple[str, dict[str, str]]]:
    yield skip_many(blank_or_comment)
    title: str = yield section_header
    pairs: list[tuple[str, str]] = yield entries
    return (title, dict(pairs))


ini: Parser[dict[str, dict[str, str]]] = many(section).skip(skip_many(blank_or_comment)).map(dict)


def parse_ini(text: str) -> dict[str, dict[str, str]]:
    """Parse INI text (every line, the last included, ends with a newline)."""
    return ini.parse_all(text)


if __name__ == "__main__":
    print(parse_ini(sys.stdin.read()))
