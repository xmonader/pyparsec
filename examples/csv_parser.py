"""A CSV reader that follows RFC 4180: quoted fields, doubled quotes, embedded
newlines and commas, and both ``\\n`` and ``\\r\\n`` line endings.

Run it: ``python examples/csv_parser.py < data.csv``
"""

from __future__ import annotations

import sys

from pyparsec import Parser, char, chars, regex

quote = char('"')
escaped_quote = chars('""').result('"')
quoted_body = (regex(r'[^"]+') | escaped_quote).many().join()
quoted_field: Parser[str] = quoted_body.between(quote, quote).label("quoted field")
bare_field: Parser[str] = regex(r'[^,"\r\n]*', expected="field")
field: Parser[str] = quoted_field | bare_field

record: Parser[list[str]] = field.sep_by1(char(","))
newline = regex(r"\r?\n", expected="newline")

# A trailing newline at the end of the file reads as one empty record, which
# is dropped.
csv: Parser[list[list[str]]] = record.sep_by1(newline).map(
    lambda rows: rows[:-1] if rows[-1] == [""] else rows
)


def read_csv(text: str) -> list[list[str]]:
    """Parse CSV text into rows of strings."""
    if text == "":
        return []
    return csv.parse_all(text)


def read_dicts(text: str) -> list[dict[str, str]]:
    """Parse CSV with a header row into a list of dicts."""
    rows = read_csv(text)
    if not rows:
        return []
    header, *body = rows
    return [dict(zip(header, row, strict=True)) for row in body]


if __name__ == "__main__":
    for row in read_csv(sys.stdin.read()):
        print(row)
