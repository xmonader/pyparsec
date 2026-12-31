"""Character-level parsers and ready-made parsers for common tokens."""

from __future__ import annotations

import re
import string
from collections.abc import Callable, Iterable
from typing import Any, TypeVar

from ._core import Parser, _Err, _Fail, _Ok, and_then, lookahead, many, many1, sep_by, sep_end_by

__all__ = [
    "Lexer",
    "alphanumword",
    "any_char",
    "any_of",
    "between",
    "char",
    "chars",
    "commaseparated_of",
    "digit",
    "digits",
    "enclosed",
    "identifier",
    "integer",
    "keyword",
    "letter",
    "letters",
    "lexeme",
    "lletter",
    "none_of",
    "num_as_int",
    "number",
    "parse_string",
    "quoted_string",
    "quotedword",
    "regex",
    "satisfy",
    "skip_space",
    "spaces",
    "string_literal",
    "surrounded_by",
    "symbol",
    "uletter",
    "until_seq",
    "whitespace",
    "word",
    "ws",
]

T = TypeVar("T")


def satisfy(predicate: Callable[[str], bool], expected: str = "a matching character") -> Parser[str]:
    """One character for which ``predicate`` is true."""
    exp = frozenset((expected,))

    def run(text: str, pos: int) -> _Ok[str] | _Fail:
        if pos < len(text):
            c = text[pos]
            if predicate(c):
                return _Ok(c, pos + 1, None)
        return _Fail(_Err(pos, exp))

    return Parser(run)


def char(c: str) -> Parser[str]:
    """Exactly the character ``c``."""
    if len(c) != 1:
        raise ValueError(f"char() needs a single character, got {c!r}; use chars() for strings")
    exp = frozenset((repr(c),))

    def run(text: str, pos: int) -> _Ok[str] | _Fail:
        if pos < len(text) and text[pos] == c:
            return _Ok(c, pos + 1, None)
        return _Fail(_Err(pos, exp))

    return Parser(run)


def chars(s: str, *, ignore_case: bool = False) -> Parser[str]:
    """Exactly the string ``s``, matched as a whole.

    On a mismatch the error points at the start of ``s``, not at the first
    differing character. With ``ignore_case=True`` the value is the text as it
    appears in the input (``chars("select", ignore_case=True)`` matches ``SELECT``).
    """
    exp = frozenset((repr(s),))
    size = len(s)
    folded = s.lower()

    def run(text: str, pos: int) -> _Ok[str] | _Fail:
        if text.startswith(s, pos):
            return _Ok(s, pos + size, None)
        found = text[pos : pos + size]
        if ignore_case and found.lower() == folded:
            return _Ok(found, pos + size, None)
        return _Fail(_Err(pos, exp, repr(found) if found else "end of input"))

    return Parser(run)


parse_string = chars


def _describe(chars_: str) -> frozenset[str]:
    if len(chars_) <= 6:
        return frozenset(repr(c) for c in chars_)
    return frozenset((f"one of {chars_!r}",))


def any_of(chars_: Iterable[str], expected: str | None = None) -> Parser[str]:
    """One character from ``chars_`` (a string or an iterable of characters)."""
    members = "".join(dict.fromkeys(chars_))
    allowed = frozenset(members)
    exp = frozenset((expected,)) if expected is not None else _describe(members)

    def run(text: str, pos: int) -> _Ok[str] | _Fail:
        if pos < len(text):
            c = text[pos]
            if c in allowed:
                return _Ok(c, pos + 1, None)
        return _Fail(_Err(pos, exp))

    return Parser(run)


def none_of(chars_: Iterable[str], expected: str | None = None) -> Parser[str]:
    """One character not in ``chars_``."""
    members = "".join(dict.fromkeys(chars_))
    banned = frozenset(members)
    exp = frozenset((expected or f"any character except {members!r}",))

    def run(text: str, pos: int) -> _Ok[str] | _Fail:
        if pos < len(text):
            c = text[pos]
            if c not in banned:
                return _Ok(c, pos + 1, None)
        return _Fail(_Err(pos, exp))

    return Parser(run)


any_char: Parser[str] = satisfy(lambda _c: True, "any character")
"""Any one character."""


def regex(
    pattern: str | re.Pattern[str],
    flags: int = 0,
    group: int | str = 0,
    expected: str | None = None,
) -> Parser[str]:
    """Match a regular expression at the current position; return ``group``.

    Much faster than character-by-character combinators for tokens such as
    numbers and identifiers.
    """
    compiled = re.compile(pattern, flags) if isinstance(pattern, str) else pattern
    exp = frozenset((expected or f"/{compiled.pattern}/",))

    def run(text: str, pos: int) -> _Ok[str] | _Fail:
        m = compiled.match(text, pos)
        if m is None:
            return _Fail(_Err(pos, exp))
        value = m.group(group)
        return _Ok(value if value is not None else "", m.end(), None)

    return Parser(run)


def until_seq(seq: str) -> Parser[str]:
    """Check that ``seq`` comes next without consuming it (suppressed, value ``""``)."""
    return lookahead(chars(seq)).result("").suppress()


# --------------------------------------------------------------------------
# Layout helpers
# --------------------------------------------------------------------------

whitespace: Parser[str] = any_of(string.whitespace, "whitespace")
"""One whitespace character."""

ws: Parser[str] = whitespace.suppress()
"""One whitespace character, suppressed in ``>>`` token lists."""

spaces: Parser[None] = many(whitespace).result(None).hidden()
"""Zero or more whitespace characters, discarded. Hidden from error messages."""


def lexeme(p: Parser[T]) -> Parser[T]:
    """``p`` followed by any whitespace, which is skipped."""
    return p.skip(spaces)


def symbol(s: str) -> Parser[str]:
    """The string ``s`` followed by any whitespace."""
    return lexeme(chars(s))


# --------------------------------------------------------------------------
# Ready-made token parsers
# --------------------------------------------------------------------------

letter: Parser[str] = any_of(string.ascii_letters, "letter")
lletter: Parser[str] = any_of(string.ascii_lowercase, "lowercase letter")
uletter: Parser[str] = any_of(string.ascii_uppercase, "uppercase letter")
digit: Parser[str] = any_of(string.digits, "digit")

digits: Parser[str] = many1(digit).join()
"""One or more digits, as a string."""

letters: Parser[str] = many1(letter).join()
"""One or more ASCII letters, as a string."""

word: Parser[str] = letters

alphanumword: Parser[str] = and_then(letter, many(letter | digit)).join().label("word")
"""A letter followed by letters and digits, as a string."""

num_as_int: Parser[int] = digits.map(int)
"""One or more digits, as an ``int``."""

integer: Parser[int] = regex(r"[+-]?[0-9]+", expected="integer").map(int)
"""An optionally signed decimal integer."""


def _to_number(s: str) -> int | float:
    if any(c in s for c in ".eE"):
        return float(s)
    return int(s)


number: Parser[int | float] = regex(
    r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?", expected="number"
).map(_to_number)
"""A JSON-style number: ``int`` without a fraction or exponent, else ``float``."""


def between(p1: Parser[Any], p2: Parser[Any], p3: Parser[Any]) -> Parser[list[Any]]:
    """``p1 >> p2 >> p3``: all three values in a token list (pyparsec 0.x behaviour).

    Use :func:`enclosed` to keep only the middle value.
    """
    return p1 >> p2 >> p3


def surrounded_by(surparser: Parser[Any], contentparser: Parser[Any]) -> Parser[list[Any]]:
    """``surparser >> contentparser >> surparser`` as a token list."""
    return surparser >> contentparser >> surparser


def enclosed(open_: Parser[Any], p: Parser[T], close: Parser[Any]) -> Parser[T]:
    """``p`` between ``open_`` and ``close``, keeping only ``p``'s value."""
    return open_.then(p).skip(close)


quotedword: Parser[str] = (enclosed(char('"'), word, char('"')) | enclosed(char("'"), word, char("'"))).label(
    "quoted word"
)
"""A word in matching double or single quotes; the value is the word."""


def commaseparated_of(p: Parser[T]) -> Parser[list[T]]:
    """Zero or more ``p`` separated by commas."""
    return sep_by(char(","), p)


# --------------------------------------------------------------------------
# Identifiers, keywords, string literals and comments
# --------------------------------------------------------------------------

identifier: Parser[str] = regex(r"[^\W\d]\w*", expected="identifier")
"""A letter or ``_`` followed by letters, digits and ``_`` (Unicode-aware, like Python)."""


def keyword(word: str) -> Parser[str]:
    """The word ``word``, not followed by an identifier character, then any whitespace.

    ``keyword("if")`` matches ``if (`` but not the start of ``iffy``.
    """
    return lexeme(regex(re.escape(word) + r"(?!\w)", expected=repr(word)))


_ESCAPES = {
    "n": "\n",
    "t": "\t",
    "r": "\r",
    "b": "\b",
    "f": "\f",
    "0": "\0",
    "\\": "\\",
    "/": "/",
    "'": "'",
    '"': '"',
}
_HEX = frozenset(string.hexdigits)


def quoted_string(quote: str = '"', expected: str = "string") -> Parser[str]:
    """A string literal in ``quote`` characters with backslash escapes; the value
    is the unescaped text.

    Escapes: ``\\n \\t \\r \\b \\f \\0 \\\\ \\/ \\' \\"``, ``\\xHH`` and
    ``\\uHHHH``. A backslash can also escape the chosen quote character
    when it does not start one of these escapes. A raw newline is an error.
    """
    if len(quote) != 1:
        raise ValueError(f"quoted_string() needs a single quote character, got {quote!r}")
    run_of_plain = re.compile(r"[^" + re.escape(quote) + r"\\\n]+")
    exp_open = frozenset((expected,))
    exp_close = frozenset((f"closing {quote!r}",))
    exp_escape = frozenset(("escape sequence",))

    def run(text: str, pos: int) -> _Ok[str] | _Fail:
        if pos >= len(text) or text[pos] != quote:
            return _Fail(_Err(pos, exp_open))
        out: list[str] = []
        i = pos + 1
        size = len(text)
        while True:
            m = run_of_plain.match(text, i)
            if m is not None:
                out.append(m.group())
                i = m.end()
            if i >= size:
                return _Fail(_Err(i, exp_close, "end of input"))
            c = text[i]
            if c == quote:
                return _Ok("".join(out), i + 1, None)
            if c == "\n":
                return _Fail(_Err(i, exp_close, "newline"))
            # a backslash
            e = text[i + 1 : i + 2]
            if e in _ESCAPES:
                out.append(_ESCAPES[e])
                i += 2
                continue
            width = {"x": 2, "u": 4}.get(e)
            digits_ = text[i + 2 : i + 2 + width] if width else ""
            if width and len(digits_) == width and all(d in _HEX for d in digits_):
                out.append(chr(int(digits_, 16)))
                i += 2 + width
                continue
            if e == quote:
                out.append(quote)
                i += 2
                continue
            found = text[i : i + 2 + (width or 0)]
            return _Fail(_Err(i, exp_escape, repr(found)))

    return Parser(run)


string_literal: Parser[str] = quoted_string('"')
"""A double-quoted string with backslash escapes; see :func:`quoted_string`."""


def skip_space(
    line_comment: str | None = None,
    block_comment: tuple[str, str] | None = None,
) -> Parser[None]:
    """Skip whitespace and comments. Hidden from error messages.

    ``skip_space(line_comment="#")`` or ``skip_space("//", ("/*", "*/"))``.
    Block comments do not nest.
    """
    parts = [r"\s+"]
    if line_comment:
        parts.append(re.escape(line_comment) + r"[^\n]*")
    if block_comment:
        start, end = block_comment
        parts.append(re.escape(start) + r"(?s:.*?)" + re.escape(end))
    pattern = re.compile("(?:" + "|".join(parts) + ")*")

    def run(text: str, pos: int) -> _Ok[None] | _Fail:
        m = pattern.match(text, pos)
        assert m is not None  # a starred pattern always matches
        if block_comment and text.startswith(block_comment[0], m.end()):
            return _Fail(_Err(m.end(), frozenset((f"end of comment {block_comment[1]!r}",)), "end of input"))
        return _Ok(None, m.end(), None)

    return Parser(run)


class Lexer:
    """Token parsers that all skip the same whitespace and comments after themselves.

    .. code-block:: python

        lex = Lexer(line_comment="#")
        let = lex.keyword("let")
        name = lex.identifier(reserved={"let", "in"})
        program = lex.space.then(many(statement))   # skip leading space once
    """

    def __init__(
        self,
        line_comment: str | None = None,
        block_comment: tuple[str, str] | None = None,
        *,
        space: Parser[None] | None = None,
    ) -> None:
        self.space: Parser[None] = space if space is not None else skip_space(line_comment, block_comment)
        """The whitespace-and-comments parser this lexer skips after each token."""
        self.integer: Parser[int] = self.lexeme(integer)
        self.number: Parser[int | float] = self.lexeme(number)
        self.string: Parser[str] = self.lexeme(string_literal)

    def lexeme(self, p: Parser[T]) -> Parser[T]:
        """``p`` followed by whitespace and comments."""
        return p.skip(self.space)

    def symbol(self, s: str) -> Parser[str]:
        """The string ``s`` followed by whitespace and comments."""
        return self.lexeme(chars(s))

    def keyword(self, word: str) -> Parser[str]:
        """``word`` not followed by an identifier character, then whitespace and comments."""
        return self.lexeme(regex(re.escape(word) + r"(?!\w)", expected=repr(word)))

    def identifier(self, reserved: Iterable[str] = ()) -> Parser[str]:
        """An identifier that is not one of ``reserved``."""
        banned = frozenset(reserved)
        return self.lexeme(identifier.filter(lambda s: s not in banned, "identifier"))

    def parens(self, p: Parser[T]) -> Parser[T]:
        """``p`` in ``( )``."""
        return p.between(self.symbol("("), self.symbol(")"))

    def brackets(self, p: Parser[T]) -> Parser[T]:
        """``p`` in ``[ ]``."""
        return p.between(self.symbol("["), self.symbol("]"))

    def braces(self, p: Parser[T]) -> Parser[T]:
        """``p`` in ``{ }``."""
        return p.between(self.symbol("{"), self.symbol("}"))

    def comma_sep(self, p: Parser[T], *, trailing: bool = False) -> Parser[list[T]]:
        """Zero or more ``p`` separated by commas (and ended by one, if ``trailing``)."""
        if trailing:
            return sep_end_by(self.symbol(","), p)
        return sep_by(self.symbol(","), p)

    def semi_sep(self, p: Parser[T], *, trailing: bool = False) -> Parser[list[T]]:
        """Zero or more ``p`` separated by semicolons (and ended by one, if ``trailing``)."""
        if trailing:
            return sep_end_by(self.symbol(";"), p)
        return sep_by(self.symbol(";"), p)
