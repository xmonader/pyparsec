from __future__ import annotations

import string

import pytest

from pyparsec import (
    Left,
    ParseError,
    Right,
    alphanumword,
    any_of,
    between,
    char,
    commaseparated_of,
    digit,
    digits,
    enclosed,
    integer,
    letter,
    letters,
    lexeme,
    lletter,
    num_as_int,
    number,
    quotedword,
    spaces,
    surrounded_by,
    symbol,
    uletter,
    whitespace,
    word,
    ws,
)


def test_letters_and_digits() -> None:
    assert letter.parse("ab") == Right("a", "b")
    assert lletter.parse("a") == Right("a", "")
    assert isinstance(lletter.parse("A"), Left)
    assert uletter.parse("A") == Right("A", "")
    assert digit.parse("7x") == Right("7", "x")
    assert digits.parse("123abc") == Right("123", "abc")
    assert letters.parse("abc1") == Right("abc", "1")
    assert word.parse("Hello, World") == Right("Hello", ", World")
    assert isinstance(word.parse("123"), Left)


def test_labels_of_builtins() -> None:
    res = digit.parse("x")
    assert isinstance(res, Left)
    assert res.error.expected == ("digit",)
    res = letter.parse("1")
    assert isinstance(res, Left)
    assert res.error.expected == ("letter",)


def test_alphanumword() -> None:
    assert alphanumword.parse("a1b2 rest") == Right("a1b2", " rest")
    assert alphanumword.parse("a") == Right("a", "")
    res = alphanumword.parse("1a")
    assert isinstance(res, Left)
    assert res.error.expected == ("word",)


def test_numbers() -> None:
    assert num_as_int.parse("123") == Right(123, "")
    assert integer.parse("-42x") == Right(-42, "x")
    assert integer.parse("+7") == Right(7, "")
    assert number.parse("0") == Right(0, "")
    assert number.parse("-1.5e3") == Right(-1500.0, "")
    assert number.parse("2E-2") == Right(0.02, "")
    assert number.parse("01") == Right(0, "1")
    assert isinstance(number.parse("."), Left)


def test_whitespace_helpers() -> None:
    assert whitespace.parse("\tx") == Right("\t", "x")
    assert (ws >> letter).parse(" a") == Right(["a"], "")
    assert spaces.then(letter).parse(" \n\t a") == Right("a", "")
    assert lexeme(digits).parse("12   x") == Right("12", "x")
    assert symbol("+").parse("+  1") == Right("+", "1")


def test_between_keeps_tokens() -> None:
    q = char('"')
    p = between(q, letters, q)
    assert p.parse('"abc"') == Right(['"', "abc", '"'], "")
    assert surrounded_by(q, letters).parse('"abc"') == Right(['"', "abc", '"'], "")


def test_enclosed_keeps_middle() -> None:
    p = enclosed(char("("), digits, char(")"))
    assert p.parse("(42)") == Right("42", "")
    res = p.parse("(42")
    assert isinstance(res, Left)
    assert res.error.expected == ("')'", "digit")


def test_quotedword_matching_quotes() -> None:
    assert quotedword.parse('"Hello"') == Right("Hello", "")
    assert quotedword.parse("'Hello'") == Right("Hello", "")
    assert isinstance(quotedword.parse("\"Hello'"), Left)
    res = quotedword.parse("Hello")
    assert isinstance(res, Left)
    assert res.error.expected == ("quoted word",)


def test_commaseparated_of() -> None:
    assert commaseparated_of(digit).parse("1,2,3") == Right(["1", "2", "3"], "")
    assert commaseparated_of(letters).parse("ab,cd") == Right(["ab", "cd"], "")


def test_hex_digits_any_of() -> None:
    hexdigit = any_of(string.hexdigits)
    assert (hexdigit * 4).join().parse_all("dEaD") == "dEaD"
    with pytest.raises(ParseError):
        (hexdigit * 4).join().parse_all("dEaZ")
