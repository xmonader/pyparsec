"""Static checks of the public types. mypy and pyright check this file; it is not run."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from pyparsec import (
    Forward,
    Group,
    Left,
    Nothing,
    Parser,
    Right,
    char,
    digit,
    digits,
    enclosed,
    many,
    num_as_int,
    number,
    optionally,
    sep_by,
    seq,
)

if TYPE_CHECKING:
    from typing_extensions import assert_type

    assert_type(char("a"), Parser[str])
    assert_type(num_as_int, Parser[int])
    assert_type(number, Parser[int | float])
    assert_type(many(digit), Parser[list[str]])
    assert_type(digit * 3, Parser[list[str]])
    assert_type(many(digit).join(), Parser[str])
    assert_type(many(digit).group(), Parser[Group[str]])
    assert_type(char("a") | num_as_int, Parser[str | int])
    assert_type(char("a") >> num_as_int, Parser[list[Any]])
    assert_type(char("a") << num_as_int, Parser[str])
    assert_type(char("a").then(num_as_int), Parser[int])
    assert_type(char("a").skip(num_as_int), Parser[str])
    assert_type(seq(char("a"), num_as_int), Parser[tuple[str, int]])
    assert_type(optionally(num_as_int), Parser[int | Nothing])
    assert_type(optionally(num_as_int, 0), Parser[int])
    assert_type(sep_by(char(","), num_as_int), Parser[list[int]])
    assert_type(enclosed(char("("), num_as_int, char(")")), Parser[int])
    assert_type(digits.map(len), Parser[int])
    assert_type(digits.bind(lambda s: num_as_int), Parser[int])

    res = num_as_int.parse("1")
    assert_type(res, Right[int] | Left)
    if isinstance(res, Right):
        assert_type(res.value, int)
        assert_type(res.unwrap(), tuple[int, str])
    assert_type(num_as_int.parse_all("1"), int)

    fwd: Forward[int] = Forward()
    fwd.define(num_as_int)
    assert_type(fwd | char("x"), Parser[int | str])

    # A list-only method on a non-list parser is a type error.
    num_as_int.join()  # type: ignore[misc]  # pyright: ignore[reportAttributeAccessIssue]
