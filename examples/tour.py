"""A guided tour of the pyparsec API, one small parser per step.

Run it and read along: ``python examples/tour.py``
"""

from __future__ import annotations

import operator
from collections.abc import Generator
from typing import Any

from pyparsec import (
    Forward,
    InfixL,
    InfixR,
    Lexer,
    Parser,
    Prefix,
    char,
    chars,
    digit,
    expression,
    generate,
    integer,
    letter,
    letters,
    lexeme,
    many,
    regex,
    seq,
    spaces,
    symbol,
)


def show(title: str, parser: Parser[Any], text: str) -> None:
    print(f"{title:<34} {text!r:<22} -> {parser.parse(text)!r}")


# 1. Single characters and strings
show("char", char("a"), "abc")
show("chars", chars("let"), "let x")
show("chars, ignoring case", chars("select", ignore_case=True), "SELECT *")
show("regex", regex(r"[0-9]+"), "123abc")

# 2. Repetition gives lists; .join() makes strings; .map() converts
show("many", many(digit), "123abc")
show("many1 + join + map(int)", digit.many1().join().map(int), "123abc")
show("repeat(2, 3)", digit.repeat(2, 3), "12345")

# 3. Sequencing: keep both, the left, the right, or a tuple
show("a >> b (token list)", letter >> digit, "a1")
show("a.skip(b) / a << b (left)", letter.skip(digit), "a1")
show("a.then(b) (right)", letter.then(digit), "a1")
show("seq(a, b, c) (tuple)", seq(letter, digit, letter), "a1b")
show("seq(...).starmap(f)", seq(integer, char("x").then(integer)).starmap(lambda w, h: w * h), "3x4")

# 4. Choice and optional parts
show("a | b", chars("yes") | chars("no"), "no!")
show("optional (default None)", char("-").optional(), "5")
show("optional with default", char("-").optional("+"), "5")

# 5. Separated lists, trailing separators, brackets
show("sep_by", integer.sep_by(symbol(",")), "1, 2, 3")
show("sep_end_by (trailing ok)", integer.sep_end_by(symbol(",")), "1, 2, 3,")
show("between", integer.sep_by(symbol(",")).between(symbol("["), symbol("]")), "[1, 2]")

# 6. Validation and positions
show("filter", integer.filter(lambda n: n < 256, "byte"), "300")
show("spanned", letters.spanned(), "hello world")
show("recognize", seq(letters, char("="), integer).recognize(), "x=1;")

# 7. A lexer: tokens that skip whitespace and comments after themselves
lex = Lexer(line_comment="#")
assignment = seq(lex.keyword("let").then(lex.identifier(reserved={"let"})), lex.symbol("=").then(lex.integer))
show("Lexer", lex.space.then(assignment), "let x = 42  # the answer")

# 8. Operator precedence: list levels from tightest to loosest
calc: Forward[int] = Forward()
calc.define(
    expression(
        lex.integer | lex.parens(calc),
        [
            [InfixR(lex.symbol("^").result(operator.pow))],
            [Prefix(lex.symbol("-").result(operator.neg))],
            [InfixL(lex.symbol("*").result(operator.mul)), InfixL(lex.symbol("/").result(operator.floordiv))],
            [InfixL(lex.symbol("+").result(operator.add)), InfixL(lex.symbol("-").result(operator.sub))],
        ],
    )
)
show("expression", calc, "2 ^ 3 ^ 2 - (1 + 2) * -4")

# 9. Recursion with Forward: nested lists
nested: Forward[Any] = Forward()
nested.define(integer | nested.sep_by(char(",")).between(char("["), char("]")))
show("Forward (recursive)", nested, "[1,[2,[3]],4]")


# 10. Do-notation with @generate: later steps can use earlier values
@generate
def length_prefixed() -> Generator[Parser[Any], Any, str]:
    n: int = yield integer.skip(char(":"))
    body: str = yield regex(rf".{{{n}}}")
    return body


show("@generate", length_prefixed, "5:hello world")

# 11. bind: choose the next parser from a value (here: the same letter again)
show("bind", letter.bind(char).recognize(), "aab")

# 12. Errors: line, column, and everything that was expected
show("error", seq(lexeme(integer), symbol("+"), integer), "1 + x")
try:
    spaces.then(integer.sep_by1(symbol(","))).parse_all("1,\n2,\n x")
except Exception as err:
    print()
    print(err)
