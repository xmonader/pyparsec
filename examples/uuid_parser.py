"""Parse a UUID with ``p * n`` repetition and the ``>>`` token list."""

from __future__ import annotations

import string
import sys

from pyparsec import Parser, any_of, char

hexdigit = any_of(string.hexdigits, "hex digit")


def hexes(count: int) -> Parser[str]:
    return (hexdigit * count).join()


dash = char("-").suppress()

# ``>>`` collects every value into a flat list; the suppressed dashes are dropped.
uuid: Parser[list[str]] = (
    hexes(8) >> dash >> hexes(4) >> dash >> hexes(4) >> dash >> hexes(4) >> dash >> hexes(12)
)


def parse_uuid(text: str) -> list[str]:
    """Return the five groups of a UUID, raising ``ParseError`` on bad input."""
    groups: list[str] = uuid.parse_all(text)
    return groups


if __name__ == "__main__":
    print(parse_uuid(sys.argv[1] if len(sys.argv) > 1 else "db9674c4-72a9-4ab9-9ddd-1d641a37cde4"))
