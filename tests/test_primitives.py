from __future__ import annotations

import re

import pytest

from pyparsec import (
    Left,
    ParseError,
    Right,
    any_char,
    any_of,
    char,
    chars,
    eof,
    none_of,
    parse_string,
    position,
    regex,
    satisfy,
)


def test_char_matches_and_reports_remaining() -> None:
    assert char("a").parse("abc") == Right("a", "bc")


def test_char_failure_is_left_with_position() -> None:
    res = char("a").parse("xbc")
    assert isinstance(res, Left)
    assert res.error.pos == 0
    assert res.error.expected == ("'a'",)
    assert res.error.unexpected == "'x'"


def test_char_on_empty_input() -> None:
    res = char("a").parse("")
    assert isinstance(res, Left)
    assert res.error.unexpected == "end of input"


def test_char_rejects_multi_character_argument() -> None:
    with pytest.raises(ValueError, match="single character"):
        char("ab")


def test_chars_is_atomic() -> None:
    res = chars("abc").parse("abx")
    assert isinstance(res, Left)
    assert res.error.pos == 0
    assert res.error.expected == ("'abc'",)
    assert res.error.unexpected == "'abx'"


def test_chars_success_and_alias() -> None:
    assert chars("let").parse("let x") == Right("let", " x")
    assert parse_string("ab").parse("abc") == Right("ab", "c")


def test_chars_empty_string_always_matches() -> None:
    assert chars("").parse("xyz") == Right("", "xyz")


def test_chars_at_end_of_input() -> None:
    res = chars("abc").parse("")
    assert isinstance(res, Left)
    assert res.error.unexpected == "end of input"


def test_any_of_accepts_string_or_iterable() -> None:
    assert any_of("abc").parse("cab") == Right("c", "ab")
    assert any_of(["x", "y"]).parse("yx") == Right("y", "x")


def test_any_of_expectation_lists_small_sets() -> None:
    res = any_of("ab").parse("z")
    assert isinstance(res, Left)
    assert res.error.expected == ("'a'", "'b'")


def test_any_of_describes_large_sets() -> None:
    res = any_of("abcdefgh").parse("z")
    assert isinstance(res, Left)
    assert res.error.expected == ("one of 'abcdefgh'",)


def test_any_of_custom_label() -> None:
    res = any_of("01", "bit").parse("2")
    assert isinstance(res, Left)
    assert res.error.expected == ("bit",)


def test_none_of() -> None:
    assert none_of('"').parse("a") == Right("a", "")
    res = none_of('"').parse('"')
    assert isinstance(res, Left)
    assert none_of("x").parse("") == none_of("x").parse("")
    assert isinstance(none_of("x").parse(""), Left)


def test_satisfy_and_any_char() -> None:
    upper = satisfy(str.isupper, "uppercase")
    assert upper.parse("Ab") == Right("A", "b")
    res = upper.parse("ab")
    assert isinstance(res, Left)
    assert res.error.expected == ("uppercase",)
    assert any_char.parse("\n") == Right("\n", "")
    assert isinstance(any_char.parse(""), Left)


def test_regex_basic_group_and_label() -> None:
    assert regex(r"[0-9]+").parse("123ab") == Right("123", "ab")
    assert regex(r"(\w+)=", group=1).parse("key=v") == Right("key", "v")
    assert regex(r"(?P<k>\w+)=", group="k").parse("key=v") == Right("key", "v")
    res = regex(r"[0-9]+", expected="number").parse("x")
    assert isinstance(res, Left)
    assert res.error.expected == ("number",)
    assert regex(re.compile("a", re.IGNORECASE)).parse("A") == Right("A", "")


def test_regex_default_label_shows_pattern() -> None:
    res = regex(r"[0-9]+").parse("x")
    assert isinstance(res, Left)
    assert res.error.expected == ("/[0-9]+/",)


def test_regex_optional_group_that_did_not_match_gives_empty_string() -> None:
    assert regex(r"a(b)?", group=1).parse("a") == Right("", "")


def test_regex_anchors_at_current_position() -> None:
    p = char("x").then(regex(r"[a-z]+"))
    assert p.parse("xabc") == Right("abc", "")
    assert isinstance(regex(r"[a-z]+").parse("1abc"), Left)


def test_eof() -> None:
    assert eof.parse("") == Right(None, "")
    res = eof.parse("a")
    assert isinstance(res, Left)
    assert res.error.expected == ("end of input",)


def test_position() -> None:
    assert chars("ab").then(position).parse("abc") == Right(2, "c")


def test_parse_rejects_non_str() -> None:
    with pytest.raises(TypeError, match="parses str"):
        char("a").parse(b"a")  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="parses str"):
        char("a").parse_all(b"a")  # type: ignore[arg-type]


def test_parse_all_requires_full_input() -> None:
    assert chars("ab").parse_all("ab") == "ab"
    with pytest.raises(ParseError) as info:
        chars("ab").parse_all("abc")
    assert info.value.pos == 2
    assert info.value.expected == ("end of input",)


def test_parse_all_raises_on_failure() -> None:
    with pytest.raises(ParseError):
        chars("ab").parse_all("x")


def test_call_is_parse() -> None:
    assert char("a")("ab") == char("a").parse("ab")
