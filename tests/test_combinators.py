from __future__ import annotations

import operator
from collections.abc import Generator
from typing import Any

import pytest

from pyparsec import (
    Forward,
    GrammarError,
    Group,
    Left,
    Nothing,
    Parser,
    Right,
    and_then,
    ap,
    chainl1,
    chainr1,
    char,
    chars,
    choice,
    count,
    digit,
    digits,
    fail,
    forward,
    generate,
    letter,
    lookahead,
    many,
    many1,
    many_till,
    n,
    not_followed_by,
    num_as_int,
    optionally,
    or_else,
    pure,
    sep_by,
    sep_by1,
    seq,
    skip_many,
    until,
    until_seq,
    whitespace,
)

a = char("a")
b = char("b")


# ---- >> token lists --------------------------------------------------------


def test_rshift_collects_tokens() -> None:
    assert (a >> b).parse("abc") == Right(["a", "b"], "c")


def test_rshift_chain_is_flat() -> None:
    assert (a >> b >> a).parse("aba") == Right(["a", "b", "a"], "")
    assert (a >> (b >> a)).parse("aba") == Right(["a", "b", "a"], "")


def test_rshift_splices_lists_and_keeps_groups() -> None:
    assert (a >> many(b)).parse("abb") == Right(["a", "b", "b"], "")
    assert (a >> many(b).group() >> a).parse("abba") == Right(["a", ["b", "b"], "a"], "")
    value = (a >> many(b).group()).parse_all("abb")
    assert isinstance(value[1], Group)


def test_rshift_drops_suppressed_values() -> None:
    p = a >> char(",").suppress() >> b
    assert p.parse("a,b") == Right(["a", "b"], "")


def test_suppressed_sequence_inside_sequence() -> None:
    p = (a >> b).suppress() >> a
    assert p.parse("aba") == Right(["a"], "")


def test_rshift_failure_reports_second_parser() -> None:
    res = (a >> b).parse("ac")
    assert isinstance(res, Left)
    assert res.error.pos == 1
    assert res.error.expected == ("'b'",)


def test_and_then_function() -> None:
    assert and_then(a, b).parse("ab") == Right(["a", "b"], "")


def test_suppress_does_not_mutate_original() -> None:
    quiet = whitespace.suppress()
    assert quiet is not whitespace
    assert (whitespace >> a).parse(" a") == Right([" ", "a"], "")
    assert (quiet >> a).parse(" a") == Right(["a"], "")


def test_lshift_keeps_left_value() -> None:
    assert (a << b).parse("abc") == Right("a", "c")
    assert (a >> b << char(";")).parse("ab;") == Right(["a", "b"], "")


def test_then_and_skip() -> None:
    assert a.then(b).parse("ab") == Right("b", "")
    assert a.skip(b).parse("ab") == Right("a", "")
    res = a.then(b).parse("ax")
    assert isinstance(res, Left)
    assert res.error.pos == 1


# ---- choice ----------------------------------------------------------------


def test_or_tries_second_from_same_position() -> None:
    p = a | b
    assert p.parse("bx") == Right("b", "x")
    assert or_else(a, b).parse("ax") == Right("a", "x")


def test_or_backtracks_after_partial_match() -> None:
    p = chars("ab") >> char("c") | chars("ab") >> char("d")
    assert p.parse("abd") == Right(["ab", "d"], "")


def test_or_merges_expectations() -> None:
    res = (a | b | char("c")).parse("z")
    assert isinstance(res, Left)
    assert res.error.expected == ("'a'", "'b'", "'c'")


def test_or_reports_furthest_failure() -> None:
    p = (a >> b >> char("c")) | (a >> char("x"))
    res = p.parse("abz")
    assert isinstance(res, Left)
    assert res.error.pos == 2
    assert res.error.expected == ("'c'",)


def test_choice() -> None:
    p = choice([a, b, char("c")])
    assert p.parse("c") == Right("c", "")
    with pytest.raises(ValueError, match="at least one"):
        choice([])


def test_choice_flattens_nested_alternatives() -> None:
    assert choice([a | b, char("c")]).parse("b") == Right("b", "")


# ---- typed sequencing ------------------------------------------------------


def test_seq_returns_tuple() -> None:
    p = seq(letter, digit, letter)
    assert p.parse("a1bz") == Right(("a", "1", "b"), "z")
    res = p.parse("a1")
    assert isinstance(res, Left)
    assert res.error.pos == 2


def test_seq_many_arguments() -> None:
    p = seq(a, a, a, a, a, a, a)
    assert p.parse_all("aaaaaaa") == ("a",) * 7


def test_map_bind_result() -> None:
    assert num_as_int.map(lambda x: x * 2).parse("21") == Right(42, "")
    assert a.result(1).parse("a") == Right(1, "")
    p = digit.bind(lambda d: count(a, int(d)))
    assert p.parse("3aaab") == Right(["a", "a", "a"], "b")
    res = p.parse("3aa")
    assert isinstance(res, Left)
    assert res.error.pos == 3


def test_set_action_alias() -> None:
    assert digits.set_action(int).parse("7") == Right(7, "")


def test_pure_and_ap() -> None:
    assert pure(5).parse("xyz") == Right(5, "xyz")
    add_one: Parser[Any] = pure(lambda x: x + 1)
    assert ap(add_one, num_as_int).parse("41") == Right(42, "")


def test_fail() -> None:
    res = fail("nope").parse("abc")
    assert isinstance(res, Left)
    assert res.error.messages == ("nope",)
    assert res.error.summary == "1:1: nope"


def test_generate() -> None:
    @generate
    def pair() -> Generator[Parser[Any], Any, tuple[str, int]]:
        key: str = yield letter
        yield char("=")
        value: int = yield num_as_int
        return (key, value)

    assert pair.parse("x=42;") == Right(("x", 42), ";")
    res = pair.parse("x=;")
    assert isinstance(res, Left)
    assert res.error.pos == 2


def test_generate_without_yield() -> None:
    @generate
    def nothing() -> Generator[Parser[Any], Any, int]:
        yield from ()
        return 7

    assert nothing.parse("abc") == Right(7, "abc")


# ---- repetition ------------------------------------------------------------


def test_many_zero_or_more() -> None:
    assert many(a).parse("aaab") == Right(["a", "a", "a"], "b")
    assert many(a).parse("bbc") == Right([], "bbc")


def test_many_is_iterative() -> None:
    text = "a" * 50_000
    assert len(many(a).parse_all(text)) == 50_000


def test_many_of_non_strings_keeps_values() -> None:
    p = many(num_as_int.skip(optionally(char(" "))))
    assert p.parse("1 2 30") == Right([1, 2, 30], "")


def test_many_returns_fresh_lists() -> None:
    p = many(a)
    first = p.parse_all("")
    first.append("z")
    assert p.parse_all("") == []


def test_many_rejects_parser_that_consumes_nothing() -> None:
    with pytest.raises(GrammarError, match="many"):
        many(optionally(a)).parse("b")
    with pytest.raises(GrammarError, match="many1"):
        many1(pure(1)).parse("b")


def test_many1() -> None:
    assert many1(a).parse("aab") == Right(["a", "a"], "b")
    res = many1(a).parse("b")
    assert isinstance(res, Left)
    assert res.error.expected == ("'a'",)


def test_method_forms() -> None:
    assert a.many().parse("aa") == Right(["a", "a"], "")
    assert a.many1().parse("a") == Right(["a"], "")
    assert a.optional().parse("b") == Right(Nothing(), "b")
    assert a.optional("z").parse("b") == Right("z", "b")
    assert digit.sep_by(char(",")).parse("1,2") == Right(["1", "2"], "")
    assert digit.sep_by1(char(",")).parse("1") == Right(["1"], "")


def test_count_and_mul() -> None:
    assert count(a, 3).parse("aaaa") == Right(["a", "a", "a"], "a")
    assert (a * 2).parse("aa") == Right(["a", "a"], "")
    assert (2 * a).parse("aa") == Right(["a", "a"], "")
    assert n(a, 0).parse("x") == Right([], "x")
    res = (a * 3).parse("aab")
    assert isinstance(res, Left)
    assert res.error.pos == 2
    with pytest.raises(ValueError, match="non-negative"):
        count(a, -1)


def test_skip_many() -> None:
    assert skip_many(a).then(b).parse("aaab") == Right("b", "")


def test_many_till() -> None:
    p = many_till(letter, char(";"))
    assert p.parse("abc;rest") == Right(["a", "b", "c"], "rest")
    assert p.parse(";") == Right([], "")
    res = p.parse("ab1")
    assert isinstance(res, Left)
    assert res.error.pos == 2
    assert res.error.expected == ("';'", "letter")
    with pytest.raises(GrammarError):
        many_till(pure(1), char(";")).parse("x")


# ---- optional and separated ------------------------------------------------


def test_optionally_does_not_consume_on_miss() -> None:
    assert optionally(a).parse("xyz") == Right(Nothing(), "xyz")
    assert optionally(a, None).parse("xyz") == Right(None, "xyz")
    assert optionally(a).parse("ayz") == Right("a", "yz")


def test_optional_in_token_list() -> None:
    p = a >> optionally(char("?"))
    assert p.parse_all("a?") == ["a", "?"]
    assert p.parse_all("a") == ["a", Nothing()]


def test_sep_by() -> None:
    p = sep_by(char(","), digit)
    assert p.parse("1,2,3") == Right(["1", "2", "3"], "")
    assert p.parse("xyz") == Right([], "xyz")
    assert p.parse("1,2,") == Right(["1", "2"], ",")


def test_sep_by1() -> None:
    p = sep_by1(char(","), num_as_int)
    assert p.parse("10,20") == Right([10, 20], "")
    assert isinstance(p.parse(""), Left)
    with pytest.raises(GrammarError):
        sep_by1(chars(""), pure(1)).parse("x")


def test_sep_by_error_hints() -> None:
    res = sep_by(char(","), digit).skip(char("]")).parse("1,2x")
    assert isinstance(res, Left)
    assert res.error.expected == ("','", "']'")


def test_chainl1_left_associative() -> None:
    minus = char("-").result(operator.sub)
    p = chainl1(num_as_int, minus)
    assert p.parse_all("10-3-2") == 5
    assert p.parse("10-x") == Right(10, "-x")
    assert isinstance(p.parse("x"), Left)


def test_chainr1_right_associative() -> None:
    power = char("^").result(operator.pow)
    p = chainr1(num_as_int, power)
    assert p.parse_all("2^3^2") == 512
    assert p.parse_all("7") == 7
    assert p.parse("2^x") == Right(2, "^x")
    assert isinstance(p.parse("x"), Left)


def test_chains_reject_empty_operands() -> None:
    plus = chars("").result(operator.add)
    with pytest.raises(GrammarError):
        chainl1(pure(1), plus).parse("x")
    with pytest.raises(GrammarError):
        chainr1(pure(1), plus).parse("x")


# ---- lookahead -------------------------------------------------------------


def test_lookahead() -> None:
    assert lookahead(chars("ab")).parse("abc") == Right("ab", "abc")
    assert isinstance(lookahead(a).parse("b"), Left)


def test_not_followed_by() -> None:
    keyword = chars("let").skip(not_followed_by(letter))
    assert keyword.parse("let x") == Right("let", " x")
    res = keyword.parse("letter")
    assert isinstance(res, Left)
    assert res.error.pos == 3
    assert res.error.unexpected == "'t'"


def test_not_followed_by_empty_match() -> None:
    res = not_followed_by(chars("")).parse("x")
    assert isinstance(res, Left)
    assert res.error.messages == ("unexpected match",)


def test_until_is_suppressed_lookahead() -> None:
    p = chars("IF") >> many1(letter | whitespace) << until(char(":"))
    assert p.parse("IF ok:") == Right(["IF", " ", "o", "k"], ":")
    assert (a >> until(b)).parse("ab") == Right(["a"], "b")
    assert isinstance(until(b).parse("a"), Left)


def test_until_seq() -> None:
    assert (a >> until_seq("bc")).parse("abc") == Right(["a"], "bc")
    assert isinstance(until_seq("bc").parse("bd"), Left)


# ---- labels ----------------------------------------------------------------


def test_label_replaces_expectation_at_start() -> None:
    res = digits.label("number").parse("x")
    assert isinstance(res, Left)
    assert res.error.expected == ("number",)


def test_label_keeps_deeper_errors() -> None:
    p = (a >> b).label("ab pair")
    res = p.parse("ax")
    assert isinstance(res, Left)
    assert res.error.expected == ("'b'",)


def test_label_on_success_hint() -> None:
    p = many(digit).label("digits").skip(char(";"))
    res = p.parse("x")
    assert isinstance(res, Left)
    assert res.error.expected == ("';'", "digits")


def test_label_keeps_suppression() -> None:
    p = a >> char(",").suppress().label("comma") >> b
    assert p.parse_all("a,b") == ["a", "b"]


def test_hidden() -> None:
    blank = many(char(" ")).hidden()
    res = blank.then(char("x")).parse("  y")
    assert isinstance(res, Left)
    assert res.error.expected == ("'x'",)
    res2 = char(" ").hidden().parse("y")
    assert isinstance(res2, Left)
    assert res2.error.expected == ()
    assert (a.suppress().hidden() >> b).parse_all("ab") == ["b"]
    deep = (a >> b).hidden()
    res3 = deep.parse("ax")
    assert isinstance(res3, Left)
    assert res3.error.expected == ("'b'",)


def test_join() -> None:
    assert many(letter).join().parse("ab1") == Right("ab", "1")
    assert sep_by(char(","), letter).join("-").parse("a,b") == Right("a-b", "")


# ---- recursion -------------------------------------------------------------


def test_forward_factory_is_a_parser() -> None:
    nested: Forward[Any] = forward(lambda: digits | listp)
    listp = (char("[").suppress() >> sep_by(char(","), nested).group() >> char("]").suppress()).map(
        lambda tokens: tokens[0]
    )
    assert nested.parse_all("[1,[2,3],[]]") == ["1", ["2", "3"], []]
    assert isinstance(nested | a, Parser)


def test_forward_define() -> None:
    expr: Forward[int] = Forward()
    expr.define(num_as_int | char("(").then(expr).skip(char(")")))
    assert expr.parse_all("((7))") == 7


def test_forward_undefined_raises() -> None:
    with pytest.raises(GrammarError, match="define"):
        Forward[int]().parse("x")


def test_from_function() -> None:
    def two_chars(text: str, pos: int) -> tuple[str, int] | None:
        return (text[pos : pos + 2], pos + 2) if len(text) - pos >= 2 else None

    p = Parser.from_function(two_chars, "two characters")
    assert p.parse("abc") == Right("ab", "c")
    res = p.parse("a")
    assert isinstance(res, Left)
    assert res.error.expected == ("two characters",)
    bad = Parser.from_function(lambda _t, pos: ("x", pos - 1), "x")
    with pytest.raises(GrammarError, match="offset"):
        bad.parse("abc")


def test_parser_repr() -> None:
    assert "Parser" in repr(a)
    assert "suppressed" in repr(a.suppress())


def test_hints_survive_count_and_many_till() -> None:
    word_then_digit = count(many(letter).join(), 1).then(digit)
    res = word_then_digit.parse("ab!")
    assert isinstance(res, Left)
    assert res.error.expected == ("digit", "letter")
    body = many_till(many1(letter).join(), char(";"))
    res2 = body.parse("ab1")
    assert isinstance(res2, Left)
    assert res2.error.expected == ("';'", "letter")
