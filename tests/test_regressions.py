"""Bugs in pyparsec 0.x, each pinned by a test so it stays fixed."""

from __future__ import annotations

from typing import Any

from pyparsec import (
    Forward,
    Left,
    Parser,
    Right,
    alphanumword,
    char,
    digit,
    forward,
    many,
    num_as_int,
    optionally,
    quotedword,
    sep_by,
    whitespace,
    ws,
)


def test_optionally_miss_keeps_remaining_input() -> None:
    # 0.x returned Right((Nothing, "")) and threw the rest of the input away.
    assert optionally(char("a")).parse("xyz").unwrap()[1] == "xyz"


def test_sep_by_empty_keeps_remaining_input() -> None:
    # 0.x returned Right(([], "")) here.
    assert sep_by(char(","), digit).parse("xyz") == Right([], "xyz")


def test_sep_by_drops_separators() -> None:
    # 0.x produced ['1', ',2,3'].
    assert sep_by(char(","), digit).parse_all("1,2,3") == ["1", "2", "3"]


def test_many_does_not_add_values_together() -> None:
    # 0.x combined values with +, so many(num_as_int) on "1 2" gave 3.
    p = many(num_as_int.skip(optionally(char(" "))))
    assert p.parse_all("1 2") == [1, 2]


def test_many_does_not_hit_recursion_limit() -> None:
    # 0.x recursed once per item and failed around 1000 items.
    assert len(many(char("a")).parse_all("a" * 10_000)) == 10_000


def test_ws_does_not_suppress_whitespace() -> None:
    # 0.x: `ws = whitespace.suppress()` set the flag on `whitespace` itself.
    assert ws is not whitespace
    assert (whitespace >> char("a")).parse_all(" a") == [" ", "a"]


def test_forward_returns_a_parser() -> None:
    # 0.x returned a plain function, so `forward(...) | p` raised TypeError.
    f: Forward[str] = forward(lambda: digit)
    assert isinstance(f, Parser)
    assert (f | char("x")).parse("x") == Right("x", "")


def test_or_error_is_informative() -> None:
    # 0.x said only "Failed at both".
    res = (char("a") | char("b")).parse("c")
    assert isinstance(res, Left)
    assert res.errmsg == "1:1: unexpected 'c', expecting 'a' or 'b'"


def test_quotedword_needs_matching_quotes() -> None:
    assert isinstance(quotedword.parse("\"Hello'"), Left)


def test_alphanumword_accepts_letters_then_digits() -> None:
    # 0.x returned ['a', '1'] for "a1" and nothing useful for "a".
    assert alphanumword.parse_all("a1") == "a1"
    assert alphanumword.parse_all("a") == "a"


def test_parsing_is_linear_not_quadratic() -> None:
    # 0.x sliced the input string at every character.
    text = "a" * 200_000
    value: list[Any] = many(char("a")).parse_all(text)
    assert len(value) == 200_000
