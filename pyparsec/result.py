"""Result and option types: ``Right``/``Left`` and ``Just``/``Nothing``."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, ClassVar, Generic, NoReturn, TypeVar, cast

from .errors import ParseError

__all__ = ["Either", "Just", "Left", "Maybe", "Nothing", "Right"]

T_co = TypeVar("T_co", covariant=True)
U = TypeVar("U")


class Either:
    """Base class of :class:`Right` (success) and :class:`Left` (failure)."""

    __slots__ = ()


class Right(Either, Generic[T_co]):
    """A successful parse: the value, the unconsumed input and its offset."""

    __slots__ = ("pos", "remaining", "value")

    value: T_co
    remaining: str
    pos: int

    def __init__(self, value: T_co, remaining: str, pos: int = 0) -> None:
        self.value = value
        self.remaining = remaining
        self.pos = pos

    @property
    def val(self) -> tuple[T_co, str]:
        """``(value, remaining)``, kept for code written against pyparsec 0.x."""
        return (self.value, self.remaining)

    def unwrap(self) -> tuple[T_co, str]:
        """Return ``(value, remaining)``."""
        return (self.value, self.remaining)

    def map(self, f: Callable[[T_co], U]) -> Right[U]:
        """Apply ``f`` to the value."""
        return Right(f(self.value), self.remaining, self.pos)

    def __bool__(self) -> bool:
        return True

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Right):
            return NotImplemented
        o: Right[object] = cast("Right[object]", other)
        return bool(self.value == o.value and self.remaining == o.remaining)

    def __hash__(self) -> int:
        return hash((Right, self.remaining))

    def __repr__(self) -> str:
        return f"Right({self.value!r}, remaining={self.remaining!r})"


class Left(Either):
    """A failed parse. :attr:`error` holds the :class:`ParseError`."""

    __slots__ = ("error",)

    error: ParseError

    def __init__(self, error: ParseError) -> None:
        self.error = error

    @property
    def errmsg(self) -> str:
        """The one-line error message, kept for code written against 0.x."""
        return self.error.summary

    def unwrap(self) -> NoReturn:
        """Raise the :class:`ParseError`."""
        raise self.error

    def map(self, f: Callable[[Any], object]) -> Left:
        """Return ``self``: there is no value to map."""
        return self

    def __bool__(self) -> bool:
        return False

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Left):
            return NotImplemented
        return self.error.summary == other.error.summary

    def __hash__(self) -> int:
        return hash((Left, self.error.summary))

    def __repr__(self) -> str:
        return f"Left({self.error.summary!r})"


class Maybe:
    """Base class of :class:`Just` and :class:`Nothing`."""

    __slots__ = ()


class Just(Maybe, Generic[T_co]):
    """A present value."""

    __slots__ = ("val",)

    val: T_co

    def __init__(self, val: T_co) -> None:
        self.val = val

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Just):
            return NotImplemented
        o: Just[object] = cast("Just[object]", other)
        return bool(self.val == o.val)

    def __hash__(self) -> int:
        return hash((Just, self.val))

    def __repr__(self) -> str:
        return f"Just({self.val!r})"


class Nothing(Maybe):
    """The absent value. ``Nothing()`` always returns the same object."""

    __slots__ = ()
    _instance: ClassVar[Nothing | None] = None

    def __new__(cls) -> Nothing:
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __bool__(self) -> bool:
        return False

    def __repr__(self) -> str:
        return "Nothing()"
