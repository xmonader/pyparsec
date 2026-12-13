"""Property-based tests (Hypothesis)."""

from __future__ import annotations

import json
import string
from typing import Any

from arithmetic import evaluate
from hypothesis import given
from hypothesis import strategies as st
from json_parser import loads

from pyparsec import (
    Left,
    Right,
    char,
    chars,
    digit,
    integer,
    line_col,
    many,
    many1,
    regex,
    sep_by,
)


@given(st.text(), st.text())
def test_chars_matches_its_own_prefix(s: str, rest: str) -> None:
    assert chars(s).parse(s + rest) == Right(s, rest)


@given(st.text(min_size=1), st.text())
def test_chars_fails_on_non_prefix(s: str, other: str) -> None:
    res = chars(s).parse(other)
    if other.startswith(s):
        assert res == Right(s, other[len(s) :])
    else:
        assert isinstance(res, Left)
        assert res.error.pos == 0


@given(st.characters(), st.integers(0, 50), st.text())
def test_many_char_counts_repetitions(c: str, k: int, tail: str) -> None:
    tail = tail.lstrip(c)
    assert many(char(c)).parse(c * k + tail) == Right([c] * k, tail)


@given(st.lists(st.integers()))
def test_sep_by_round_trips_integer_lists(values: list[int]) -> None:
    text = ",".join(str(v) for v in values)
    assert sep_by(char(","), integer).parse_all(text) == values


@given(st.text(alphabet=string.digits + "abc", max_size=30))
def test_combinator_and_regex_digits_agree(text: str) -> None:
    by_combinator = many1(digit).join().parse(text)
    by_regex = regex(r"[0-9]+").parse(text)
    assert bool(by_combinator) == bool(by_regex)
    if isinstance(by_combinator, Right):
        assert by_combinator == by_regex


@given(st.text(alphabet="ab\nc", max_size=40), st.data())
def test_line_col_matches_splitting(text: str, data: st.DataObject) -> None:
    pos = data.draw(st.integers(0, len(text)))
    lines = text[:pos].split("\n")
    assert line_col(text, pos) == (len(lines), len(lines[-1]) + 1)


@given(st.text(max_size=5))
def test_choice_errors_do_not_depend_on_order(text: str) -> None:
    p, q = chars("ab"), chars("xy")
    left, right = (p | q).parse(text), (q | p).parse(text)
    assert bool(left) == bool(right)
    if isinstance(left, Left) and isinstance(right, Left):
        assert left.error.summary == right.error.summary


json_values = st.recursive(
    st.none() | st.booleans() | st.integers() | st.floats(allow_nan=False, allow_infinity=False) | st.text(),
    lambda children: st.lists(children) | st.dictionaries(st.text(), children),
    max_leaves=25,
)


@given(json_values, st.booleans(), st.sampled_from([None, 2]))
def test_json_example_round_trips(value: Any, ascii_only: bool, indent: int | None) -> None:
    text = json.dumps(value, ensure_ascii=ascii_only, indent=indent)
    assert loads(text) == json.loads(text)


exprs = st.recursive(
    st.integers(0, 100).map(str),
    lambda sub: (
        st.tuples(sub, st.sampled_from(["+", "-", "*"]), sub).map(lambda t: f"({t[0]} {t[1]} {t[2]})")
        | st.tuples(sub, st.sampled_from(["+", "-", "*"]), sub).map(lambda t: f"{t[0]}{t[1]}{t[2]}")
    ),
    max_leaves=12,
)


@given(exprs)
def test_arithmetic_matches_python(expr: str) -> None:
    assert evaluate(expr) == eval(expr)
