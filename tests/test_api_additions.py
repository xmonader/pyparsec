"""Tests for the combinators added while writing the example gallery."""

from __future__ import annotations

import operator

import pytest

from pyparsec import (
    Forward,
    GrammarError,
    InfixL,
    InfixN,
    InfixR,
    Left,
    Lexer,
    ParseError,
    Postfix,
    Prefix,
    Right,
    Spanned,
    char,
    chars,
    digit,
    end_by,
    end_by1,
    expression,
    identifier,
    integer,
    keyword,
    letter,
    letters,
    lexeme,
    number,
    pure,
    quoted_string,
    repeat,
    sep_end_by,
    sep_end_by1,
    seq,
    skip_space,
    string_literal,
    symbol,
)


def calc() -> Forward[int | float]:
    expr: Forward[int | float] = Forward()
    term = lexeme(number) | expr.between(symbol("("), symbol(")"))
    expr.define(
        expression(
            term,
            [
                [Postfix(symbol("!").result(lambda x: x * 10))],
                [InfixR(symbol("^").result(operator.pow))],
                [Prefix(symbol("-").result(operator.neg))],
                [InfixL(symbol("*").result(operator.mul)), InfixL(symbol("/").result(operator.truediv))],
                [InfixL(symbol("+").result(operator.add)), InfixL(symbol("-").result(operator.sub))],
                [InfixN(symbol("<").result(operator.lt)), InfixN(symbol("=").result(operator.eq))],
            ],
        )
    )
    return expr


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("1+2*3", 7),
        ("(1+2)*3", 9),
        ("10-3-2", 5),
        ("2^3^2", 512),
        ("-2^2", -4),
        ("- -3", 3),
        ("2!", 20),
        ("2!!", 200),
        ("-2!", -20),
        ("1 < 2", True),
        ("1 + 1 = 2", True),
        ("8 / 4 / 2", 1.0),
    ],
)
def test_expression(text: str, value: object) -> None:
    assert calc().parse_all(text) == value


def test_expression_non_associative_chain_is_an_error() -> None:
    with pytest.raises(ParseError) as info:
        calc().parse_all("1 < 2 < 3")
    assert info.value.column == 7


@pytest.mark.parametrize("text", ["1 < 2 < 3", "1 < 2 = 3"])
def test_expression_non_associative_prefix_error(text: str) -> None:
    result = calc().parse(text)
    assert isinstance(result, Left)
    assert result.error.column == 7


def test_expression_leaves_incomplete_operator_for_outer_parser() -> None:
    assert calc().parse("1 <") == Right(1, "<")
    assert calc().skip(symbol("<")).parse_all("1 <") == 1


def test_expression_errors() -> None:
    with pytest.raises(ParseError) as info:
        calc().parse_all("1 +")
    assert info.value.expected == ("'('", "'-'", "number")


def test_expression_rejects_mixed_associativity() -> None:
    with pytest.raises(ValueError, match="cannot mix"):
        expression(
            integer, [[InfixL(char("+").result(operator.add)), InfixR(char("^").result(operator.pow))]]
        )


def test_expression_empty_table() -> None:
    assert expression(integer, []).parse_all("5") == 5


def test_repeat() -> None:
    assert digit.repeat(2, 3).parse("12345") == Right(["1", "2", "3"], "45")
    assert repeat(digit, 2).parse("12345") == Right(["1", "2", "3", "4", "5"], "")
    assert not digit.repeat(2, 3).parse("1x")
    assert digit.repeat(0, 0).parse("1") == Right([], "1")
    with pytest.raises(ValueError, match="min <= max"):
        repeat(digit, 3, 2)
    with pytest.raises(GrammarError):
        repeat(pure(1), 1).parse("")


def test_sep_end_by() -> None:
    assert sep_end_by(char(","), digit).parse("1,2,") == Right(["1", "2"], "")
    assert sep_end_by(char(","), digit).parse("1,2x") == Right(["1", "2"], "x")
    assert sep_end_by(char(","), digit).parse("x") == Right([], "x")
    assert integer.sep_end_by(char(";")).parse("1;2") == Right([1, 2], "")
    assert not sep_end_by1(char(","), digit).parse(",")
    with pytest.raises(GrammarError):
        sep_end_by(pure(None), pure(1)).parse("x")


def test_end_by() -> None:
    assert end_by(char(";"), digit).parse("1;2;3") == Right(["1", "2"], "3")
    assert integer.end_by(char(";")).parse("") == Right([], "")
    assert not end_by1(char(";"), digit).parse("1")


def test_between_method() -> None:
    assert integer.between(char("<"), char(">")).parse_all("<5>") == 5


def test_starmap() -> None:
    assert seq(letter, digit).starmap(lambda a, b: a + b).parse_all("a1") == "a1"
    assert seq(integer).starmap(lambda x: x + 1).parse_all("1") == 2
    many_parts = seq(*[digit] * 8).starmap(lambda *ds: "".join(ds))
    assert many_parts.parse_all("12345678") == "12345678"


def test_filter() -> None:
    byte = integer.filter(lambda n: n < 256, "byte")
    assert byte.parse_all("255") == 255
    with pytest.raises(ParseError) as info:
        byte.parse_all("300")
    assert info.value.column == 1
    assert info.value.expected == ("byte",)
    assert info.value.unexpected == "'300'"
    assert not pure(0).filter(bool, "truthy").parse("")


def test_spanned_and_recognize() -> None:
    assert char(" ").then(letters.spanned()).parse_all(" ab") == Spanned("ab", 1, 3)
    assert seq(letter, digit).recognize().parse("a1z") == Right("a1", "z")
    assert not letter.spanned().parse("1")
    assert not letter.recognize().parse("1")


def test_optional_method_defaults_to_none() -> None:
    assert char("a").optional().parse("b") == Right(None, "b")


def test_chars_ignore_case() -> None:
    p = chars("select", ignore_case=True)
    assert p.parse("SeLeCt x") == Right("SeLeCt", " x")
    assert p.parse("select") == Right("select", "")
    assert not p.parse("selec")
    assert not chars("a").parse("A")


def test_identifier_and_keyword() -> None:
    assert identifier.parse("héllo_1 x") == Right("héllo_1", " x")
    assert not identifier.parse("1abc")
    assert keyword("if").parse("if (x)") == Right("if", "(x)")
    res = keyword("if").parse("iffy")
    assert not res


def test_quoted_string() -> None:
    assert string_literal.parse_all(r'"a\nb\t\"\\\/\b\f\r\0\x41é"') == 'a\nb\t"\\/\b\f\r\0Aé'
    assert quoted_string("'").parse_all(r"'it\'s'") == "it's"
    assert string_literal.parse_all('""') == ""


def test_quoted_string_custom_delimiter() -> None:
    assert quoted_string("`").parse(r"`foo\`bar`!") == Right("foo`bar", "!")
    assert quoted_string("x").parse_all(r"x\x41x") == "A"


@pytest.mark.parametrize(
    ("text", "column", "message"),
    [
        ('"abc', 5, "closing"),
        ('"a\nb"', 3, "closing"),
        (r'"a\q"', 3, "escape sequence"),
        (r'"\u12"', 2, "escape sequence"),
        ('"a\\', 3, "escape sequence"),
        ("x", 1, "string"),
    ],
)
def test_quoted_string_errors(text: str, column: int, message: str) -> None:
    with pytest.raises(ParseError) as info:
        string_literal.parse_all(text)
    assert info.value.column == column
    assert any(message in e for e in info.value.expected)


def test_quoted_string_needs_one_character() -> None:
    with pytest.raises(ValueError, match="single quote"):
        quoted_string("''")


def test_skip_space() -> None:
    sp = skip_space("#", ("/*", "*/"))
    assert sp.parse(" # c\n /* a\n b */ x") == Right(None, "x")
    assert skip_space().parse("  x") == Right(None, "x")
    with pytest.raises(ParseError) as info:
        sp.parse_all("  /* open")
    assert info.value.column == 3
    assert info.value.expected == ("end of comment '*/'",)


def test_lexer() -> None:
    lex = Lexer(line_comment="--")
    stmt = seq(lex.keyword("let"), lex.identifier({"let"}), lex.symbol("="), lex.integer)
    assert lex.space.then(stmt).parse_all("-- hi\nlet x = 1 -- one") == ("let", "x", "=", 1)
    assert lex.parens(lex.comma_sep(lex.number)).parse_all("(1, 2.5)") == [1, 2.5]
    assert lex.brackets(lex.comma_sep(lex.integer, trailing=True)).parse_all("[1, 2, ]") == [1, 2]
    assert lex.braces(lex.semi_sep(lex.string)).parse_all('{"a"; "b"}') == ["a", "b"]
    assert lex.semi_sep(lex.integer, trailing=True).parse_all("1; 2;") == [1, 2]
    with pytest.raises(ParseError) as info:
        lex.identifier({"let"}).parse_all("let")
    assert info.value.expected == ("identifier",)
    custom = Lexer(space=char(" ").many().result(None))
    assert custom.symbol("a").parse("a   b") == Right("a", "b")
