"""Roman numerals, from I to MMMCMXCIX, rejecting malformed ones like ``IIII`` or ``IC``.

The grammar is one alternative per decimal digit, tried longest first, which
is exactly how the numerals are written.

Run it: ``python examples/roman_numerals.py MCMXCIV``
"""

from __future__ import annotations

import sys

from pyparsec import Parser, chars, choice, pure, seq


def _digit(one: str, five: str, ten: str, scale: int) -> Parser[int]:
    """The numerals for one decimal digit, e.g. I, V and X for units."""
    spellings = {
        9: one + ten,
        8: five + one * 3,
        7: five + one * 2,
        6: five + one,
        5: five,
        4: one + five,
        3: one * 3,
        2: one * 2,
        1: one,
    }
    options = [chars(text).result(n * scale) for n, text in spellings.items() if text]
    return choice(options) | pure(0)


thousands = choice([chars("M" * n).result(1000 * n) for n in (3, 2, 1)]) | pure(0)
hundreds = _digit("C", "D", "M", 100)
tens = _digit("X", "L", "C", 10)
units = _digit("I", "V", "X", 1)

roman: Parser[int] = (
    seq(thousands, hundreds, tens, units)
    .map(sum)
    .filter(lambda n: n > 0, "roman numeral")
    .label("roman numeral")
)


def from_roman(text: str) -> int:
    """``from_roman("MCMXCIV") == 1994``; raises ``ParseError`` on bad numerals."""
    return roman.parse_all(text.upper())


def to_roman(n: int) -> str:
    """The inverse, for checking: ``to_roman(1994) == "MCMXCIV"``."""
    if not 0 < n < 4000:
        raise ValueError("roman numerals cover 1 to 3999")
    out = []
    for value, letters in [
        (1000, "M"),
        (900, "CM"),
        (500, "D"),
        (400, "CD"),
        (100, "C"),
        (90, "XC"),
        (50, "L"),
        (40, "XL"),
        (10, "X"),
        (9, "IX"),
        (5, "V"),
        (4, "IV"),
        (1, "I"),
    ]:
        while n >= value:
            out.append(letters)
            n -= value
    return "".join(out)


if __name__ == "__main__":
    print(from_roman(sys.argv[1] if len(sys.argv) > 1 else "MCMXCIV"))
