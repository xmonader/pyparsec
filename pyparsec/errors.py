"""Error types raised and returned by pyparsec."""

from __future__ import annotations

from collections.abc import Iterable

__all__ = ["GrammarError", "ParseError", "line_col"]


def line_col(text: str, pos: int) -> tuple[int, int]:
    """Return the 1-based ``(line, column)`` of offset ``pos`` in ``text``.

    Lines are separated by ``"\\n"``. Columns count characters, so a tab is one
    column.
    """
    pos = max(0, min(pos, len(text)))
    line = text.count("\n", 0, pos) + 1
    start = text.rfind("\n", 0, pos) + 1
    return line, pos - start + 1


def _join_alternatives(items: Iterable[str]) -> str:
    parts = sorted(set(items))
    if len(parts) == 1:
        return parts[0]
    return ", ".join(parts[:-1]) + " or " + parts[-1]


class ParseError(Exception):
    """A parse failure, with its position and what the parser expected.

    ``str(error)`` gives a multi-line report with the offending line and a caret;
    :attr:`summary` gives the one-line form.
    """

    text: str
    pos: int
    line: int
    column: int
    expected: tuple[str, ...]
    unexpected: str | None
    messages: tuple[str, ...]

    def __init__(
        self,
        text: str,
        pos: int,
        expected: Iterable[str] = (),
        unexpected: str | None = None,
        messages: Iterable[str] = (),
    ) -> None:
        self.text = text
        self.pos = pos
        self.line, self.column = line_col(text, pos)
        self.expected = tuple(sorted(set(expected)))
        self.messages = tuple(dict.fromkeys(messages))
        if unexpected is None and (self.expected or not self.messages):
            unexpected = "end of input" if pos >= len(text) else repr(text[pos])
        self.unexpected = unexpected
        super().__init__(self.summary)

    @property
    def summary(self) -> str:
        """One line: ``line:column: unexpected X, expecting Y``."""
        parts: list[str] = []
        if self.unexpected is not None:
            parts.append(f"unexpected {self.unexpected}")
        if self.expected:
            parts.append(f"expecting {_join_alternatives(self.expected)}")
        parts.extend(self.messages)
        detail = ", ".join(parts) if parts else "parse error"
        return f"{self.line}:{self.column}: {detail}"

    @property
    def source_line(self) -> str:
        """The full line of input that contains the error position."""
        pos = max(0, min(self.pos, len(self.text)))
        start = self.text.rfind("\n", 0, pos) + 1
        end = self.text.find("\n", pos)
        if end == -1:
            end = len(self.text)
        return self.text[start:end]

    def __str__(self) -> str:
        gutter = " " * len(str(self.line))
        caret = " " * (self.column - 1) + "^"
        return f"{self.summary}\n{gutter} |\n{self.line} | {self.source_line}\n{gutter} | {caret}"

    def __repr__(self) -> str:
        return f"ParseError({self.summary!r})"

    def __reduce__(
        self,
    ) -> tuple[type[ParseError], tuple[str, int, tuple[str, ...], str | None, tuple[str, ...]]]:
        return (ParseError, (self.text, self.pos, self.expected, self.unexpected, self.messages))


class GrammarError(Exception):
    """Raised for a grammar that can never work, found while parsing.

    For example, ``many(p)`` where ``p`` succeeds without consuming input would
    loop forever, so it raises this instead.
    """
