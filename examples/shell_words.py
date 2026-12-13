"""Split a command line into words the way a POSIX shell does: single quotes
are literal, double quotes allow ``\\"``, ``\\$`` and ``\\\\``, a backslash
escapes the next character outside quotes, and adjacent pieces join into one
word (``a"b c"'d'`` is ``ab cd``). Also splits on ``|``, ``&&``, ``||`` and ``;``.

Run it: ``python examples/shell_words.py "grep -n 'hello world' *.py | wc -l"``
"""

from __future__ import annotations

import sys

from pyparsec import Parser, any_char, char, chars, choice, regex, skip_many

blank = skip_many(regex(r"[ \t\n]+")).hidden()

single = regex(r"'([^']*)'", group=1, expected="closing '")
dq_piece = regex(r'[^"\\]+') | char("\\").then(regex(r'[$`"\\\n]')) | regex(r"\\")
double = dq_piece.many().join().between(char('"'), char('"').label("closing '\"'"))
escaped = char("\\").then(any_char)
plain = regex(r"[^\s'\"\\|&;]+", expected="word")

word: Parser[str] = (single | double | escaped | plain).many1().join().label("word")
words: Parser[list[str]] = blank.then(word.skip(blank).many())

operator = choice([chars(op) for op in ("&&", "||", "|", ";")]).label("operator")
pipeline: Parser[list[list[str] | str]] = blank.then((word.skip(blank).many1() | operator.skip(blank)).many())


def split(command: str) -> list[str]:
    """Like ``shlex.split`` for the cases above."""
    return words.parse_all(command)


def split_pipeline(command: str) -> list[list[str] | str]:
    """``"a b | c"`` -> ``[["a", "b"], "|", ["c"]]``."""
    return pipeline.parse_all(command)


if __name__ == "__main__":
    print(split_pipeline(sys.argv[1] if len(sys.argv) > 1 else "grep -n 'hello world' *.py | wc -l"))
