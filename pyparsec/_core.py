"""The parser type and the core combinators.

A parser is a function ``(text, pos) -> reply`` over the whole input string and an
offset, so no input is ever copied while parsing. Alternatives backtrack: ``p | q``
tries ``q`` from the same offset whenever ``p`` fails. Errors follow the
"furthest failure" rule: the reported error is the one at the largest offset,
and the expectations of all failures at that offset are merged, so messages
read like ``unexpected 'x', expecting digit or ','``.
"""

from __future__ import annotations

from collections.abc import Callable, Generator, Iterable
from dataclasses import dataclass
from functools import reduce
from typing import Any, Generic, NoReturn, ParamSpec, TypeVar, overload

from .errors import GrammarError, ParseError
from .result import Left, Nothing, Right

T = TypeVar("T")
U = TypeVar("U")
V = TypeVar("V")
T_co = TypeVar("T_co", covariant=True)
A = TypeVar("A")
B = TypeVar("B")
C = TypeVar("C")
D = TypeVar("D")
E = TypeVar("E")
F = TypeVar("F")
P = ParamSpec("P")

_EMPTY: frozenset[str] = frozenset()
_MISSING: Any = object()


# --------------------------------------------------------------------------
# Internal reply protocol
# --------------------------------------------------------------------------


class _Err:
    """A lightweight failure record; turned into a ParseError only at the top."""

    __slots__ = ("expected", "messages", "pos", "unexpected")

    def __init__(
        self,
        pos: int,
        expected: frozenset[str] = _EMPTY,
        unexpected: str | None = None,
        messages: tuple[str, ...] = (),
    ) -> None:
        self.pos = pos
        self.expected = expected
        self.unexpected = unexpected
        self.messages = messages


@overload
def _merge(a: _Err | None, b: _Err) -> _Err: ...
@overload
def _merge(a: _Err, b: _Err | None) -> _Err: ...
@overload
def _merge(a: _Err | None, b: _Err | None) -> _Err | None: ...
def _merge(a: _Err | None, b: _Err | None) -> _Err | None:
    """Keep the failure at the furthest offset; merge the two on a tie."""
    if a is None or a is b:
        return b
    if b is None:
        return a
    if a.pos != b.pos:
        return a if a.pos > b.pos else b
    messages = a.messages + tuple(m for m in b.messages if m not in a.messages)
    return _Err(
        a.pos,
        a.expected | b.expected,
        a.unexpected if a.unexpected is not None else b.unexpected,
        messages,
    )


class _Ok(Generic[T_co]):
    __slots__ = ("err", "pos", "value")

    def __init__(self, value: T_co, pos: int, err: _Err | None) -> None:
        self.value = value
        self.pos = pos
        # The furthest failure seen on the way, kept so a later failure can
        # report "expecting X or Y" with the alternatives that were tried.
        self.err = err


class _Fail:
    __slots__ = ("err",)

    def __init__(self, err: _Err) -> None:
        self.err = err


def _to_error(text: str, err: _Err) -> ParseError:
    return ParseError(text, err.pos, err.expected, err.unexpected, err.messages)


class Group(list[T]):
    """A list that ``>>`` keeps as one token instead of splicing it.

    Made by :meth:`Parser.group`.
    """

    __slots__ = ()


def _add_token(out: list[Any], value: object) -> None:
    if isinstance(value, list) and not isinstance(value, Group):
        items: list[Any] = value  # pyright: ignore[reportUnknownVariableType]
        out.extend(items)
    else:
        out.append(value)


# --------------------------------------------------------------------------
# Parser
# --------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Spanned(Generic[T_co]):
    """A parsed value with the offsets ``[start, end)`` it came from."""

    value: T_co
    start: int
    end: int


class Parser(Generic[T_co]):
    """A parser that produces a value of type ``T_co``.

    Run it with :meth:`parse` (or by calling it), which returns :class:`Right`
    or :class:`Left`, or with :meth:`parse_all`, which requires the whole input
    to be consumed and raises :class:`ParseError` on failure.
    """

    __slots__ = ("_alts", "_fn", "_seq", "_suppressed")

    def __init__(self, fn: Callable[[str, int], _Ok[T_co] | _Fail]) -> None:
        """Wrap a low-level parse function. Most code should build parsers
        from the combinators, or from :meth:`from_function`."""
        self._fn = fn
        self._suppressed = False
        self._seq: tuple[Parser[Any], ...] | None = None
        self._alts: tuple[Parser[Any], ...] | None = None

    # ---- running -------------------------------------------------------

    def parse(self, text: str) -> Right[T_co] | Left:
        """Parse a prefix of ``text``.

        Returns ``Right(value, remaining)`` on success and ``Left(error)`` on
        failure. The input does not have to be consumed in full.
        """
        if not isinstance(text, str):  # pyright: ignore[reportUnnecessaryIsInstance]
            raise TypeError(f"pyparsec parses str, not {type(text).__name__}")
        r = self._fn(text, 0)
        if isinstance(r, _Fail):
            return Left(_to_error(text, r.err))
        return Right(r.value, text[r.pos :], r.pos)

    def __call__(self, text: str) -> Right[T_co] | Left:
        """Same as :meth:`parse`."""
        return self.parse(text)

    def parse_all(self, text: str) -> T_co:
        """Parse all of ``text`` and return the value.

        Raises :class:`ParseError` if the parser fails or input is left over.
        """
        if not isinstance(text, str):  # pyright: ignore[reportUnnecessaryIsInstance]
            raise TypeError(f"pyparsec parses str, not {type(text).__name__}")
        r = self._fn(text, 0)
        if isinstance(r, _Fail):
            raise _to_error(text, r.err)
        if r.pos != len(text):
            raise _to_error(text, _merge(r.err, _Err(r.pos, _END)))
        return r.value

    # ---- construction --------------------------------------------------

    @staticmethod
    def from_function(fn: Callable[[str, int], tuple[U, int] | None], expected: str) -> Parser[U]:
        """Make a parser from ``fn(text, pos)``.

        ``fn`` returns ``(value, new_pos)`` on success or ``None`` on failure;
        on failure the error says it expected ``expected`` at ``pos``.
        ``new_pos`` must not be less than ``pos``.
        """
        exp = frozenset((expected,))

        def run(text: str, pos: int) -> _Ok[U] | _Fail:
            out = fn(text, pos)
            if out is None:
                return _Fail(_Err(pos, exp))
            value, new_pos = out
            if new_pos < pos or new_pos > len(text):
                raise GrammarError(f"from_function parser for {expected} returned offset {new_pos} at {pos}")
            return _Ok(value, new_pos, None)

        return Parser(run)

    # ---- operators -----------------------------------------------------

    def __rshift__(self, other: Parser[Any]) -> Parser[list[Any]]:
        """``a >> b``: a then b, collecting their values into a token list.

        List values are spliced in (use :meth:`group` to keep one as a single
        token) and values of :meth:`suppress`-ed parsers are left out.
        """
        return and_then(self, other)

    def __lshift__(self, other: Parser[Any]) -> Parser[T_co]:
        """``a << b``: a then b, keeping only a's value (same as ``a.skip(b)``)."""
        return self.skip(other)

    def __or__(self, other: Parser[U]) -> Parser[T_co | U]:
        """``a | b``: a, or else b from the same position."""
        return or_else(self, other)

    def __mul__(self, times: int) -> Parser[list[T_co]]:
        """``p * n``: exactly ``n`` repetitions of p."""
        return count(self, times)

    __rmul__ = __mul__

    # ---- transforming --------------------------------------------------

    def map(self, f: Callable[[T_co], U]) -> Parser[U]:
        """Apply ``f`` to the parsed value."""
        fn = self._fn

        def run(text: str, pos: int) -> _Ok[U] | _Fail:
            r = fn(text, pos)
            if isinstance(r, _Fail):
                return r
            return _Ok(f(r.value), r.pos, r.err)

        return Parser(run)

    set_action = map

    def result(self, value: U) -> Parser[U]:
        """Run this parser and return ``value`` in place of its own value."""
        return self.map(_const(value))

    def bind(self, f: Callable[[T_co], Parser[U]]) -> Parser[U]:
        """Monadic bind: run this parser, pass its value to ``f``, run the result."""
        fn = self._fn

        def run(text: str, pos: int) -> _Ok[U] | _Fail:
            r = fn(text, pos)
            if isinstance(r, _Fail):
                return r
            r2 = f(r.value)._fn(text, r.pos)
            if isinstance(r2, _Fail):
                return _Fail(_merge(r.err, r2.err))
            return _Ok(r2.value, r2.pos, _merge(r.err, r2.err))

        return Parser(run)

    def then(self, other: Parser[U]) -> Parser[U]:
        """Run this parser, then ``other``; keep ``other``'s value."""
        return _pair(self, other, _second)

    def skip(self, other: Parser[Any]) -> Parser[T_co]:
        """Run this parser, then ``other``; keep this parser's value."""
        return _pair(self, other, _first)

    @overload
    def starmap(self: Parser[tuple[A]], f: Callable[[A], U]) -> Parser[U]: ...
    @overload
    def starmap(self: Parser[tuple[A, B]], f: Callable[[A, B], U]) -> Parser[U]: ...
    @overload
    def starmap(self: Parser[tuple[A, B, C]], f: Callable[[A, B, C], U]) -> Parser[U]: ...
    @overload
    def starmap(self: Parser[tuple[A, B, C, D]], f: Callable[[A, B, C, D], U]) -> Parser[U]: ...
    @overload
    def starmap(self: Parser[tuple[A, B, C, D, E]], f: Callable[[A, B, C, D, E], U]) -> Parser[U]: ...
    @overload
    def starmap(self: Parser[tuple[A, B, C, D, E, F]], f: Callable[[A, B, C, D, E, F], U]) -> Parser[U]: ...
    @overload
    def starmap(self: Parser[tuple[Any, ...]], f: Callable[..., U]) -> Parser[U]: ...
    def starmap(self: Parser[tuple[Any, ...]], f: Callable[..., U]) -> Parser[U]:
        """Call ``f(*value)`` on a tuple value: ``seq(name, eq, value).starmap(Pair)``."""

        def call(args: tuple[Any, ...]) -> U:
            return f(*args)

        return self.map(call)

    def filter(self, predicate: Callable[[T_co], bool], expected: str) -> Parser[T_co]:
        """Succeed only if ``predicate(value)`` is true; otherwise fail where this
        parser started, expecting ``expected``.

        ``identifier.filter(lambda s: s not in KEYWORDS, "identifier")``
        """
        fn = self._fn
        exp = frozenset((expected,))

        def run(text: str, pos: int) -> _Ok[T_co] | _Fail:
            r = fn(text, pos)
            if isinstance(r, _Fail):
                return r
            if predicate(r.value):
                return r
            found = text[pos : r.pos]
            return _Fail(_Err(pos, exp, repr(found) if found else None))

        return Parser(run)

    def spanned(self) -> Parser[Spanned[T_co]]:
        """Wrap the value with the offsets it was parsed between.

        Use :func:`line_col` on ``span.start`` for a line and column.
        """
        fn = self._fn

        def run(text: str, pos: int) -> _Ok[Spanned[T_co]] | _Fail:
            r = fn(text, pos)
            if isinstance(r, _Fail):
                return r
            return _Ok(Spanned(r.value, pos, r.pos), r.pos, r.err)

        return Parser(run)

    def recognize(self) -> Parser[str]:
        """Return the slice of input this parser matched instead of its value."""
        fn = self._fn

        def run(text: str, pos: int) -> _Ok[str] | _Fail:
            r = fn(text, pos)
            if isinstance(r, _Fail):
                return r
            return _Ok(text[pos : r.pos], r.pos, r.err)

        return Parser(run)

    def label(self, name: str) -> Parser[T_co]:
        """Name this parser in error messages: ``expecting <name>``.

        The name replaces what the parser would expect at the position where
        it starts. Failures deeper inside it are reported as they are.
        """
        fn = self._fn
        exp = frozenset((name,))

        def run(text: str, pos: int) -> _Ok[T_co] | _Fail:
            r = fn(text, pos)
            e = r.err
            if e is None or e.pos != pos:
                return r
            e2 = _Err(pos, exp, e.unexpected, e.messages)
            if isinstance(r, _Fail):
                return _Fail(e2)
            return _Ok(r.value, r.pos, e2)

        p = Parser(run)
        p._suppressed = self._suppressed
        return p

    def hidden(self) -> Parser[T_co]:
        """Leave this parser out of ``expecting ...`` lists.

        Failures at its start, and the hints it leaves where it stops, are
        dropped. Useful for whitespace and comments, which would otherwise
        appear in every error message.
        """
        fn = self._fn

        def run(text: str, pos: int) -> _Ok[T_co] | _Fail:
            r = fn(text, pos)
            if isinstance(r, _Fail):
                f = r.err
                if f.pos != pos:
                    return r
                return _Fail(_Err(pos, _EMPTY, f.unexpected, f.messages))
            e = r.err
            if e is not None and e.pos in (pos, r.pos):
                return _Ok(r.value, r.pos, None)
            return r

        p = Parser(run)
        p._suppressed = self._suppressed
        return p

    def suppress(self) -> Parser[T_co]:
        """Return a copy whose value ``>>`` leaves out of its token list.

        The original parser is not changed.
        """
        p = Parser(self._fn)
        p._suppressed = True
        return p

    def group(self: Parser[list[U]]) -> Parser[Group[U]]:
        """Wrap a list value so ``>>`` keeps it as one nested token."""
        return self.map(Group)

    def join(self: Parser[Iterable[str]], sep: str = "") -> Parser[str]:
        """Join a parsed sequence of strings: ``many(digit).join()``."""
        return self.map(sep.join)

    # ---- repetition shortcuts -----------------------------------------

    def many(self) -> Parser[list[T_co]]:
        """Zero or more repetitions. Same as :func:`many`."""
        return many(self)

    def many1(self) -> Parser[list[T_co]]:
        """One or more repetitions. Same as :func:`many1`."""
        return many1(self)

    @overload
    def optional(self) -> Parser[T_co | None]: ...
    @overload
    def optional(self, default: U) -> Parser[T_co | U]: ...
    def optional(self, default: Any = None) -> Parser[Any]:
        """This parser, or ``default`` (``None`` if not given) without consuming input.

        The function :func:`optionally` defaults to ``Nothing()`` instead, as in 0.x.
        """
        return optionally(self, default)

    def repeat(self, min: int, max: int | None = None) -> Parser[list[T_co]]:
        """Between ``min`` and ``max`` repetitions (no upper bound if ``max`` is None)."""
        return repeat(self, min, max)

    def sep_by(self, sep: Parser[Any]) -> Parser[list[T_co]]:
        """Zero or more of this parser separated by ``sep``."""
        return sep_by(sep, self)

    def sep_by1(self, sep: Parser[Any]) -> Parser[list[T_co]]:
        """One or more of this parser separated by ``sep``."""
        return sep_by1(sep, self)

    def sep_end_by(self, sep: Parser[Any]) -> Parser[list[T_co]]:
        """Zero or more of this parser separated, and optionally ended, by ``sep``."""
        return sep_end_by(sep, self)

    def end_by(self, sep: Parser[Any]) -> Parser[list[T_co]]:
        """Zero or more of this parser, each followed by ``sep``."""
        return end_by(sep, self)

    def between(self, open_: Parser[Any], close: Parser[Any]) -> Parser[T_co]:
        """This parser between ``open_`` and ``close``, keeping only its value."""
        return open_.then(self).skip(close)

    def __repr__(self) -> str:
        kind = "suppressed " if self._suppressed else ""
        return f"<{kind}Parser at {id(self):#x}>"


_END = frozenset(("end of input",))


def _const(value: U) -> Callable[[object], U]:
    def f(_ignored: object) -> U:
        return value

    return f


def _first(a: A, _b: object) -> A:
    return a


def _second(_a: object, b: B) -> B:
    return b


def _pair(p1: Parser[A], p2: Parser[B], combine: Callable[[A, B], V]) -> Parser[V]:
    f1 = p1._fn
    f2 = p2._fn

    def run(text: str, pos: int) -> _Ok[V] | _Fail:
        r1 = f1(text, pos)
        if isinstance(r1, _Fail):
            return r1
        r2 = f2(text, r1.pos)
        if isinstance(r2, _Fail):
            return _Fail(_merge(r1.err, r2.err))
        return _Ok(combine(r1.value, r2.value), r2.pos, _merge(r1.err, r2.err))

    return Parser(run)


# --------------------------------------------------------------------------
# Sequencing and choice
# --------------------------------------------------------------------------


def and_then(p1: Parser[Any], p2: Parser[Any]) -> Parser[list[Any]]:
    """``p1 >> p2``: run both, collecting their values into a flat token list."""
    parts = (p1._seq or (p1,)) + (p2._seq or (p2,))
    steps = tuple((p._fn, p._suppressed) for p in parts)

    def run(text: str, pos: int) -> _Ok[list[Any]] | _Fail:
        out: list[Any] = []
        err: _Err | None = None
        for fn, suppressed in steps:
            r = fn(text, pos)
            if isinstance(r, _Fail):
                return _Fail(_merge(err, r.err))
            if r.err is not None:
                err = _merge(err, r.err)
            pos = r.pos
            if not suppressed:
                _add_token(out, r.value)
        return _Ok(out, pos, err)

    p = Parser(run)
    p._seq = parts
    return p


def or_else(p1: Parser[A], p2: Parser[B]) -> Parser[A | B]:
    """``p1 | p2``: try p1; if it fails, try p2 at the same position."""
    return _choice((p1._alts or (p1,)) + (p2._alts or (p2,)))


def _choice(parts: tuple[Parser[Any], ...]) -> Parser[Any]:
    fns = tuple(p._fn for p in parts)

    def run(text: str, pos: int) -> _Ok[Any] | _Fail:
        err: _Err | None = None
        for fn in fns:
            r = fn(text, pos)
            if isinstance(r, _Ok):
                if err is None:
                    return r
                return _Ok(r.value, r.pos, _merge(err, r.err))
            err = _merge(err, r.err)
        assert err is not None
        return _Fail(err)

    p: Parser[Any] = Parser(run)
    p._alts = parts
    return p


def choice(parsers: Iterable[Parser[T]]) -> Parser[T]:
    """The first of ``parsers`` that succeeds."""
    parts: tuple[Parser[Any], ...] = ()
    for p in parsers:
        parts += p._alts or (p,)
    if not parts:
        raise ValueError("choice() needs at least one parser")
    return _choice(parts)


@overload
def seq(p1: Parser[A], /) -> Parser[tuple[A]]: ...
@overload
def seq(p1: Parser[A], p2: Parser[B], /) -> Parser[tuple[A, B]]: ...
@overload
def seq(p1: Parser[A], p2: Parser[B], p3: Parser[C], /) -> Parser[tuple[A, B, C]]: ...
@overload
def seq(p1: Parser[A], p2: Parser[B], p3: Parser[C], p4: Parser[D], /) -> Parser[tuple[A, B, C, D]]: ...
@overload
def seq(
    p1: Parser[A], p2: Parser[B], p3: Parser[C], p4: Parser[D], p5: Parser[E], /
) -> Parser[tuple[A, B, C, D, E]]: ...
@overload
def seq(
    p1: Parser[A], p2: Parser[B], p3: Parser[C], p4: Parser[D], p5: Parser[E], p6: Parser[F], /
) -> Parser[tuple[A, B, C, D, E, F]]: ...
@overload
def seq(*parsers: Parser[Any]) -> Parser[tuple[Any, ...]]: ...
def seq(*parsers: Parser[Any]) -> Parser[tuple[Any, ...]]:
    """Run parsers in order and return their values as a tuple (typed)."""
    fns = tuple(p._fn for p in parsers)

    def run(text: str, pos: int) -> _Ok[tuple[Any, ...]] | _Fail:
        out: list[Any] = []
        err: _Err | None = None
        for fn in fns:
            r = fn(text, pos)
            if isinstance(r, _Fail):
                return _Fail(_merge(err, r.err))
            if r.err is not None:
                err = _merge(err, r.err)
            pos = r.pos
            out.append(r.value)
        return _Ok(tuple(out), pos, err)

    return Parser(run)


def generate(fn: Callable[[], Generator[Parser[Any], Any, T]]) -> Parser[T]:
    """Build a parser from a generator function, like Haskell's do-notation.

    Each ``yield p`` runs ``p`` and evaluates to its value; ``return x`` makes
    ``x`` the parser's value::

        @generate
        def pair():
            key = yield word
            yield char("=")
            value = yield digits
            return (key, value)
    """

    def run(text: str, pos: int) -> _Ok[T] | _Fail:
        gen = fn()
        err: _Err | None = None
        try:
            p = next(gen)
            while True:
                r = p._fn(text, pos)
                if isinstance(r, _Fail):
                    gen.close()
                    return _Fail(_merge(err, r.err))
                if r.err is not None:
                    err = _merge(err, r.err)
                pos = r.pos
                p = gen.send(r.value)
        except StopIteration as stop:
            value: T = stop.value
            return _Ok(value, pos, err)

    return Parser(run)


# --------------------------------------------------------------------------
# Primitives
# --------------------------------------------------------------------------


def pure(x: T) -> Parser[T]:
    """Succeed with ``x`` without consuming input."""
    return Parser(lambda _text, pos: _Ok(x, pos, None))


def fail(message: str) -> Parser[NoReturn]:
    """Always fail with ``message``."""
    msgs = (message,)
    return Parser(lambda _text, pos: _Fail(_Err(pos, messages=msgs)))


def _eof(text: str, pos: int) -> _Ok[None] | _Fail:
    if pos >= len(text):
        return _Ok(None, pos, None)
    return _Fail(_Err(pos, _END))


eof: Parser[None] = Parser(_eof)
"""Succeed only at the end of input."""

position: Parser[int] = Parser(lambda _text, pos: _Ok(pos, pos, None))
"""Return the current offset without consuming input."""


def lookahead(p: Parser[T]) -> Parser[T]:
    """Run ``p`` without consuming input."""
    fn = p._fn

    def run(text: str, pos: int) -> _Ok[T] | _Fail:
        r = fn(text, pos)
        if isinstance(r, _Fail):
            return r
        return _Ok(r.value, pos, None)

    return Parser(run)


def not_followed_by(p: Parser[Any]) -> Parser[None]:
    """Succeed, consuming nothing, only if ``p`` fails here."""
    fn = p._fn

    def run(text: str, pos: int) -> _Ok[None] | _Fail:
        r = fn(text, pos)
        if isinstance(r, _Fail):
            return _Ok(None, pos, None)
        found = text[pos : r.pos]
        return _Fail(
            _Err(
                pos,
                unexpected=repr(found) if found else None,
                messages=() if found else ("unexpected match",),
            )
        )

    return Parser(run)


def until(p: Parser[Any]) -> Parser[str]:
    """Check that ``p`` matches here without consuming input.

    The value is ``""`` and the parser comes suppressed, so ``a << until(b)``
    and ``a >> until(b)`` read as "a, when followed by b".
    """
    return lookahead(p).result("").suppress()


# --------------------------------------------------------------------------
# Repetition
# --------------------------------------------------------------------------


def _no_progress(name: str, pos: int) -> GrammarError:
    return GrammarError(
        f"{name}() was given a parser that succeeded without consuming input "
        f"at offset {pos}; this would loop forever"
    )


def many(parser: Parser[T]) -> Parser[list[T]]:
    """Zero or more repetitions of ``parser``, as a list."""
    fn = parser._fn

    def run(text: str, pos: int) -> _Ok[list[T]] | _Fail:
        values: list[T] = []
        err: _Err | None = None
        while True:
            r = fn(text, pos)
            if isinstance(r, _Fail):
                return _Ok(values, pos, _merge(err, r.err))
            if r.pos == pos:
                raise _no_progress("many", pos)
            if r.err is not None:
                err = _merge(err, r.err)
            values.append(r.value)
            pos = r.pos

    return Parser(run)


def many1(parser: Parser[T]) -> Parser[list[T]]:
    """One or more repetitions of ``parser``, as a list."""
    fn = parser._fn
    rest = many(parser)._fn

    def run(text: str, pos: int) -> _Ok[list[T]] | _Fail:
        r = fn(text, pos)
        if isinstance(r, _Fail):
            return r
        if r.pos == pos:
            raise _no_progress("many1", pos)
        r2 = rest(text, r.pos)
        assert isinstance(r2, _Ok)
        r2.value.insert(0, r.value)
        return _Ok(r2.value, r2.pos, _merge(r.err, r2.err))

    return Parser(run)


def skip_many(parser: Parser[Any]) -> Parser[None]:
    """Zero or more repetitions of ``parser``, discarding the values."""
    return many(parser).result(None)


def count(parser: Parser[T], times: int) -> Parser[list[T]]:
    """Exactly ``times`` repetitions of ``parser``, as a list."""
    if times < 0:
        raise ValueError("count() needs a non-negative number of repetitions")
    fn = parser._fn

    def run(text: str, pos: int) -> _Ok[list[T]] | _Fail:
        values: list[T] = []
        err: _Err | None = None
        for _ in range(times):
            r = fn(text, pos)
            if isinstance(r, _Fail):
                return _Fail(_merge(err, r.err))
            if r.err is not None:
                err = _merge(err, r.err)
            values.append(r.value)
            pos = r.pos
        return _Ok(values, pos, err)

    return Parser(run)


n = count


def many_till(parser: Parser[T], end: Parser[Any]) -> Parser[list[T]]:
    """Repetitions of ``parser`` until ``end`` matches; ``end`` is consumed."""
    fn = parser._fn
    end_fn = end._fn

    def run(text: str, pos: int) -> _Ok[list[T]] | _Fail:
        values: list[T] = []
        err: _Err | None = None
        while True:
            re = end_fn(text, pos)
            if isinstance(re, _Ok):
                return _Ok(values, re.pos, _merge(err, re.err))
            err = _merge(err, re.err)
            r = fn(text, pos)
            if isinstance(r, _Fail):
                return _Fail(_merge(err, r.err))
            if r.pos == pos:
                raise _no_progress("many_till", pos)
            if r.err is not None:
                err = _merge(err, r.err)
            values.append(r.value)
            pos = r.pos

    return Parser(run)


@overload
def optionally(parser: Parser[T]) -> Parser[T | Nothing]: ...
@overload
def optionally(parser: Parser[T], default: U) -> Parser[T | U]: ...
def optionally(parser: Parser[Any], default: Any = _MISSING) -> Parser[Any]:
    """``parser``, or ``default`` (``Nothing()`` if not given) without consuming input."""
    fallback: Any = Nothing() if default is _MISSING else default
    fn = parser._fn

    def run(text: str, pos: int) -> _Ok[Any] | _Fail:
        r = fn(text, pos)
        if isinstance(r, _Fail):
            return _Ok(fallback, pos, r.err)
        return r

    return Parser(run)


option = optionally


def sep_by1(sep: Parser[Any], parser: Parser[T]) -> Parser[list[T]]:
    """One or more ``parser`` separated by ``sep``; separators are dropped.

    Note the argument order: separator first, as in pyparsec 0.x.
    """
    pf = parser._fn
    sf = sep._fn

    def run(text: str, pos: int) -> _Ok[list[T]] | _Fail:
        r = pf(text, pos)
        if isinstance(r, _Fail):
            return r
        values = [r.value]
        pos = r.pos
        err = r.err
        while True:
            rs = sf(text, pos)
            if isinstance(rs, _Fail):
                return _Ok(values, pos, _merge(err, rs.err))
            rp = pf(text, rs.pos)
            if isinstance(rp, _Fail):
                return _Ok(values, pos, _merge(err, _merge(rs.err, rp.err)))
            if rp.pos == pos:
                raise _no_progress("sep_by", pos)
            err = _merge(err, _merge(rs.err, rp.err))
            values.append(rp.value)
            pos = rp.pos

    return Parser(run)


def sep_by(sep: Parser[Any], parser: Parser[T]) -> Parser[list[T]]:
    """Zero or more ``parser`` separated by ``sep``; separators are dropped."""
    fn = sep_by1(sep, parser)._fn

    def run(text: str, pos: int) -> _Ok[list[T]] | _Fail:
        r = fn(text, pos)
        if isinstance(r, _Fail):
            return _Ok([], pos, r.err)
        return r

    return Parser(run)


def chainl1(parser: Parser[T], op: Parser[Callable[[T, T], T]]) -> Parser[T]:
    """One or more ``parser`` separated by ``op``, combined left-associatively.

    ``op`` yields the function that combines two values, e.g.
    ``char("-").result(operator.sub)``.
    """
    pf = parser._fn
    of = op._fn

    def run(text: str, pos: int) -> _Ok[T] | _Fail:
        r = pf(text, pos)
        if isinstance(r, _Fail):
            return r
        acc = r.value
        pos = r.pos
        err = r.err
        while True:
            ro = of(text, pos)
            if isinstance(ro, _Fail):
                return _Ok(acc, pos, _merge(err, ro.err))
            rp = pf(text, ro.pos)
            if isinstance(rp, _Fail):
                return _Ok(acc, pos, _merge(err, _merge(ro.err, rp.err)))
            if rp.pos == pos:
                raise _no_progress("chainl1", pos)
            err = _merge(err, _merge(ro.err, rp.err))
            acc = ro.value(acc, rp.value)
            pos = rp.pos

    return Parser(run)


def chainr1(parser: Parser[T], op: Parser[Callable[[T, T], T]]) -> Parser[T]:
    """One or more ``parser`` separated by ``op``, combined right-associatively."""
    pf = parser._fn
    of = op._fn

    def run(text: str, pos: int) -> _Ok[T] | _Fail:
        r = pf(text, pos)
        if isinstance(r, _Fail):
            return r
        values = [r.value]
        ops: list[Callable[[T, T], T]] = []
        pos = r.pos
        err = r.err
        while True:
            ro = of(text, pos)
            if isinstance(ro, _Fail):
                err = _merge(err, ro.err)
                break
            rp = pf(text, ro.pos)
            if isinstance(rp, _Fail):
                err = _merge(err, _merge(ro.err, rp.err))
                break
            if rp.pos == pos:
                raise _no_progress("chainr1", pos)
            err = _merge(err, _merge(ro.err, rp.err))
            ops.append(ro.value)
            values.append(rp.value)
            pos = rp.pos
        acc = values[-1]
        for f, v in zip(reversed(ops), reversed(values[:-1]), strict=True):
            acc = f(v, acc)
        return _Ok(acc, pos, err)

    return Parser(run)


def repeat(parser: Parser[T], min: int, max: int | None = None) -> Parser[list[T]]:
    """Between ``min`` and ``max`` repetitions of ``parser`` (unbounded if ``max`` is None)."""
    if min < 0 or (max is not None and max < min):
        raise ValueError(f"repeat() needs 0 <= min <= max, got min={min}, max={max}")
    fn = parser._fn

    def run(text: str, pos: int) -> _Ok[list[T]] | _Fail:
        values: list[T] = []
        err: _Err | None = None
        while max is None or len(values) < max:
            r = fn(text, pos)
            if isinstance(r, _Fail):
                err = _merge(err, r.err)
                if len(values) < min:
                    return _Fail(err)
                return _Ok(values, pos, err)
            if r.pos == pos:
                raise _no_progress("repeat", pos)
            err = _merge(err, r.err)
            values.append(r.value)
            pos = r.pos
        return _Ok(values, pos, err)

    return Parser(run)


def sep_end_by1(sep: Parser[Any], parser: Parser[T]) -> Parser[list[T]]:
    """One or more ``parser`` separated by ``sep``, with an optional trailing ``sep``."""
    pf = parser._fn
    sf = sep._fn

    def run(text: str, pos: int) -> _Ok[list[T]] | _Fail:
        r = pf(text, pos)
        if isinstance(r, _Fail):
            return r
        values = [r.value]
        pos = r.pos
        err = r.err
        while True:
            rs = sf(text, pos)
            if isinstance(rs, _Fail):
                return _Ok(values, pos, _merge(err, rs.err))
            err = _merge(err, rs.err)
            rp = pf(text, rs.pos)
            if isinstance(rp, _Fail):
                return _Ok(values, rs.pos, _merge(err, rp.err))
            if rp.pos == pos:
                raise _no_progress("sep_end_by", pos)
            err = _merge(err, rp.err)
            values.append(rp.value)
            pos = rp.pos

    return Parser(run)


def sep_end_by(sep: Parser[Any], parser: Parser[T]) -> Parser[list[T]]:
    """Zero or more ``parser`` separated by ``sep``, with an optional trailing ``sep``.

    ``sep_end_by(symbol(","), item)`` reads ``a, b, c`` and ``a, b, c,``.
    """
    fn = sep_end_by1(sep, parser)._fn

    def run(text: str, pos: int) -> _Ok[list[T]] | _Fail:
        r = fn(text, pos)
        if isinstance(r, _Fail):
            return _Ok([], pos, r.err)
        return r

    return Parser(run)


def end_by(sep: Parser[Any], parser: Parser[T]) -> Parser[list[T]]:
    """Zero or more ``parser``, each followed by ``sep`` (statements ending in ``;``)."""
    return many(parser.skip(sep))


def end_by1(sep: Parser[Any], parser: Parser[T]) -> Parser[list[T]]:
    """One or more ``parser``, each followed by ``sep``."""
    return many1(parser.skip(sep))


# --------------------------------------------------------------------------
# Operator-precedence expressions
# --------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Prefix(Generic[T]):
    """A prefix operator for :func:`expression`, like unary ``-``. May repeat."""

    op: Parser[Callable[[T], T]]


@dataclass(frozen=True, slots=True)
class Postfix(Generic[T]):
    """A postfix operator for :func:`expression`, like factorial ``!``. May repeat."""

    op: Parser[Callable[[T], T]]


@dataclass(frozen=True, slots=True)
class InfixL(Generic[T]):
    """A left-associative binary operator: ``a - b - c`` is ``(a - b) - c``."""

    op: Parser[Callable[[T, T], T]]


@dataclass(frozen=True, slots=True)
class InfixR(Generic[T]):
    """A right-associative binary operator: ``a ^ b ^ c`` is ``a ^ (b ^ c)``."""

    op: Parser[Callable[[T, T], T]]


@dataclass(frozen=True, slots=True)
class InfixN(Generic[T]):
    """A non-associative binary operator: ``a < b`` parses, ``a < b < c`` is an error."""

    op: Parser[Callable[[T, T], T]]


Operator = Prefix[T] | Postfix[T] | InfixL[T] | InfixR[T] | InfixN[T]


def _apply_unary(parts: tuple[list[Callable[[T], T]], T, list[Callable[[T], T]]]) -> T:
    prefixes, value, postfixes = parts
    for g in postfixes:
        value = g(value)
    for f in reversed(prefixes):
        value = f(value)
    return value


def _level(term: Parser[T], ops: list[Operator[T]]) -> Parser[T]:
    pre = [o.op for o in ops if isinstance(o, Prefix)]
    post = [o.op for o in ops if isinstance(o, Postfix)]
    left = [o.op for o in ops if isinstance(o, InfixL)]
    right = [o.op for o in ops if isinstance(o, InfixR)]
    non = [o.op for o in ops if isinstance(o, InfixN)]
    if sum(1 for kind in (left, right, non) if kind) > 1:
        raise ValueError("expression(): one precedence level cannot mix InfixL, InfixR and InfixN operators")
    operand = term
    if pre or post:
        empty: Parser[list[Callable[[T], T]]] = pure([])
        prefix_p = many(choice(pre)) if pre else empty
        postfix_p = many(choice(post)) if post else empty
        operand = seq(prefix_p, term, postfix_p).map(_apply_unary)
    if left:
        return chainl1(operand, choice(left))
    if right:
        return chainr1(operand, choice(right))
    if non:
        op = choice(non)
        rest = seq(op, operand).optional()
        end = not_followed_by(op)

        def tail(x: T) -> Parser[T]:
            def finish(pair: tuple[Callable[[T, T], T], T] | None) -> Parser[T]:
                if pair is None:
                    return pure(x)
                f, y = pair
                return end.map(lambda _: f(x, y))

            return rest.bind(finish)

        return operand.bind(tail)
    return operand


def expression(term: Parser[T], table: Iterable[Iterable[Operator[T]]]) -> Parser[T]:
    """Build an expression parser from ``term`` and an operator table.

    ``table`` lists precedence levels from the tightest binding to the loosest;
    each level is a list of :class:`Prefix`, :class:`Postfix`, :class:`InfixL`,
    :class:`InfixR` or :class:`InfixN` operators. For parentheses, make ``term``
    refer back to the result through a :class:`Forward`.

    .. code-block:: python

        expr = Forward()
        term = lexeme(number) | expr.between(symbol("("), symbol(")"))
        expr.define(expression(term, [
            [InfixR(symbol("^").result(operator.pow))],
            [Prefix(symbol("-").result(operator.neg))],
            [InfixL(symbol("*").result(operator.mul)), InfixL(symbol("/").result(operator.truediv))],
            [InfixL(symbol("+").result(operator.add)), InfixL(symbol("-").result(operator.sub))],
        ]))
    """
    p = term
    for level in table:
        p = _level(p, list(level))
    return p


# --------------------------------------------------------------------------
# Recursion
# --------------------------------------------------------------------------


class Forward(Parser[T]):
    """A parser defined later, for recursive grammars.

    Either pass a zero-argument function that returns the parser
    (``Forward(lambda: value)``), or call :meth:`define` once the parser exists.
    """

    __slots__ = ("_factory", "_target")

    def __init__(self, factory: Callable[[], Parser[T]] | None = None) -> None:
        self._factory = factory
        self._target: Parser[T] | None = None
        super().__init__(self._run)

    def define(self, parser: Parser[T]) -> None:
        """Set the parser this forward reference stands for."""
        self._target = parser

    def _run(self, text: str, pos: int) -> _Ok[T] | _Fail:
        target = self._target
        if target is None:
            if self._factory is None:
                raise GrammarError("Forward parser used before define() was called")
            target = self._target = self._factory()
        return target._fn(text, pos)


def forward(factory: Callable[[], Parser[T]]) -> Forward[T]:
    """A parser that calls ``factory()`` (once, on first use) to get the real parser."""
    return Forward(factory)


# --------------------------------------------------------------------------
# Utilities kept from pyparsec 0.x
# --------------------------------------------------------------------------


def ap(pf: Parser[Callable[[T], U]], px: Parser[T]) -> Parser[U]:
    """Applicative apply: run ``pf`` then ``px`` and apply the function to the value."""
    return _pair(pf, px, lambda f, x: f(x))


def compose(f: Callable[P, T], g: Callable[[T], U]) -> Callable[P, U]:
    """Function composition: ``compose(f, g)(x) == g(f(x))``."""

    def composed(*args: P.args, **kwargs: P.kwargs) -> U:
        return g(f(*args, **kwargs))

    return composed


def flatten(items: Iterable[Any]) -> list[Any]:
    """Flatten one level of lists: ``[1, [2, 3]] -> [1, 2, 3]``."""
    out: list[Any] = []
    for item in items:
        _add_token(out, item)
    return out


foldl = reduce


def run_parser(p: Parser[T], inp: str) -> Right[T] | Left:
    """Same as ``p.parse(inp)``."""
    return p.parse(inp)


def parse_zero_or_more(parser: Parser[T], inp: str) -> tuple[list[T], str]:
    """Same as ``many(parser).parse(inp).unwrap()``."""
    return many(parser).parse(inp).unwrap()
