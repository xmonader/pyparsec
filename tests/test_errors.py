from __future__ import annotations

import pickle

import pytest

from pyparsec import (
    GrammarError,
    Left,
    ParseError,
    char,
    chars,
    digit,
    digits,
    eof,
    fail,
    letter,
    line_col,
    many,
    sep_by,
    symbol,
)


def _error(res: object) -> ParseError:
    assert isinstance(res, Left)
    return res.error


def test_line_col() -> None:
    text = "ab\ncd\n\nef"
    assert line_col(text, 0) == (1, 1)
    assert line_col(text, 2) == (1, 3)
    assert line_col(text, 3) == (2, 1)
    assert line_col(text, 6) == (3, 1)
    assert line_col(text, 7) == (4, 1)
    assert line_col(text, len(text)) == (4, 3)
    assert line_col(text, 999) == (4, 3)
    assert line_col(text, -5) == (1, 1)


def test_error_on_later_line() -> None:
    p = sep_by(char("\n"), many(letter).join()).skip(eof)
    err = _error(p.parse("abc\nde1f"))
    assert (err.line, err.column) == (2, 3)
    assert err.source_line == "de1f"
    assert err.unexpected == "'1'"


def test_summary_and_pretty_report() -> None:
    err = _error(digits.skip(char(",")).parse("12x"))
    assert err.summary == "1:3: unexpected 'x', expecting ',' or digit"
    assert str(err) == ("1:3: unexpected 'x', expecting ',' or digit\n  |\n1 | 12x\n  |   ^")
    assert repr(err) == "ParseError(\"1:3: unexpected 'x', expecting ',' or digit\")"
    assert err.args == (err.summary,)


def test_report_gutter_widens_with_line_number() -> None:
    text = "\n" * 11 + "x"
    err = _error(many(char("\n")).then(digit).parse(text))
    assert err.line == 12
    assert str(err).splitlines()[2] == "12 | x"


def test_expected_alternatives_are_sorted_and_deduplicated() -> None:
    p = char("b") | char("a") | char("b")
    err = _error(p.parse("z"))
    assert err.expected == ("'a'", "'b'")
    assert "expecting 'a' or 'b'" in err.summary


def test_three_alternatives_use_commas() -> None:
    err = _error((char("a") | char("b") | char("c")).parse("z"))
    assert "expecting 'a', 'b' or 'c'" in err.summary


def test_end_of_input_unexpected() -> None:
    err = _error(chars("abc").parse(""))
    assert err.summary == "1:1: unexpected end of input, expecting 'abc'"


def test_messages_merge_with_expectations() -> None:
    p = char("a") | fail("custom problem")
    err = _error(p.parse("z"))
    assert err.summary == "1:1: unexpected 'z', expecting 'a', custom problem"


def test_message_only_error() -> None:
    err = ParseError("abc", 1, messages=["boom", "boom"])
    assert err.messages == ("boom",)
    assert err.unexpected is None
    assert err.summary == "1:2: boom"


def test_empty_error() -> None:
    err = ParseError("abc", 1, expected=[], unexpected="thing")
    assert err.summary == "1:2: unexpected thing"
    bare = ParseError("", 0, unexpected=None, messages=[])
    assert bare.summary == "1:1: unexpected end of input"


def test_left_unwrap_raises() -> None:
    res = char("a").parse("b")
    assert isinstance(res, Left)
    with pytest.raises(ParseError):
        res.unwrap()


def test_hints_from_many_reach_final_error() -> None:
    err = _error(many(digit).skip(eof).parse("12a"))
    assert err.expected == ("digit", "end of input")


def test_symbol_whitespace_is_hidden_from_errors() -> None:
    p = symbol("[").then(symbol("]"))
    err = _error(p.parse("[   x"))
    assert err.expected == ("']'",)
    assert err.column == 5


def test_parse_all_reports_leftover_with_hints() -> None:
    with pytest.raises(ParseError) as info:
        digits.parse_all("123abc")
    assert info.value.expected == ("digit", "end of input")
    assert info.value.column == 4


def test_grammar_error_is_not_a_parse_error() -> None:
    assert not issubclass(GrammarError, ParseError)


def test_column_counts_characters_not_bytes() -> None:
    err = _error(chars("é").then(char("x")).parse("éy"))
    assert err.column == 2


def test_parse_error_pickles() -> None:
    err = _error(digits.skip(char(",")).parse("12x"))
    copy = pickle.loads(pickle.dumps(err))
    assert isinstance(copy, ParseError)
    assert copy.summary == err.summary
    assert str(copy) == str(err)
