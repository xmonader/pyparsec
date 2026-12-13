from __future__ import annotations

import pytest

from pyparsec import Either, Just, Left, Maybe, Nothing, ParseError, Right, char


def test_right_accessors() -> None:
    r = Right(1, "rest", 3)
    assert r.value == 1
    assert r.remaining == "rest"
    assert r.pos == 3
    assert r.val == (1, "rest")
    assert r.unwrap() == (1, "rest")
    assert bool(r)
    assert isinstance(r, Either)


def test_right_map_and_equality() -> None:
    assert Right(2, "x").map(lambda v: v * 10) == Right(20, "x")
    assert Right(1, "x") != Right(1, "y")
    assert Right(1, "x") != Right(2, "x")
    assert Right(1, "x").__eq__(5) is NotImplemented
    assert hash(Right(1, "x")) == hash(Right(2, "x"))
    assert repr(Right("a", "bc")) == "Right('a', remaining='bc')"


def test_left_accessors() -> None:
    res = char("a").parse("b")
    assert isinstance(res, Left)
    assert not res
    assert isinstance(res, Either)
    assert res.errmsg == "1:1: unexpected 'b', expecting 'a'"
    assert res.map(lambda v: v) is res
    assert repr(res) == "Left(\"1:1: unexpected 'b', expecting 'a'\")"
    with pytest.raises(ParseError):
        res.unwrap()


def test_left_equality() -> None:
    l1 = char("a").parse("b")
    l2 = char("a").parse("b")
    l3 = char("a").parse("c")
    assert l1 == l2
    assert l1 != l3
    assert hash(l1) == hash(l2)
    assert isinstance(l1, Left)
    assert l1.__eq__(5) is NotImplemented


def test_maybe() -> None:
    assert Nothing() is Nothing()
    assert not Nothing()
    assert repr(Nothing()) == "Nothing()"
    assert isinstance(Nothing(), Maybe)
    j = Just(3)
    assert j.val == 3
    assert j == Just(3)
    assert j != Just(4)
    assert j.__eq__(3) is NotImplemented
    assert hash(j) == hash(Just(3))
    assert repr(j) == "Just(3)"
    assert isinstance(j, Maybe)
