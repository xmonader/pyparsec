"""An arithmetic evaluator with precedence, associativity and parentheses.

Run it: ``python examples/arithmetic.py "2 * (3 + 4) - 2 ^ 3 ^ 2"``
"""

from __future__ import annotations

import operator
import sys
from collections.abc import Callable

from pyparsec import Forward, Parser, chainl1, chainr1, enclosed, lexeme, number, spaces, symbol

Num = int | float
BinOp = Callable[[Num, Num], Num]


def _op(sym: str, fn: BinOp) -> Parser[BinOp]:
    return symbol(sym).result(fn)


expr: Forward[Num] = Forward()

atom: Parser[Num] = (lexeme(number) | enclosed(symbol("("), expr, symbol(")"))).label("number or '('")
power: Parser[Num] = chainr1(atom, _op("^", operator.pow))
unary: Forward[Num] = Forward()
unary.define(symbol("-").then(unary).map(operator.neg) | power)
term: Parser[Num] = chainl1(unary, _op("*", operator.mul) | _op("/", operator.truediv))
expr.define(chainl1(term, _op("+", operator.add) | _op("-", operator.sub)))

calculator: Parser[Num] = spaces.then(expr)


def evaluate(text: str) -> Num:
    """Evaluate an expression, raising ``pyparsec.ParseError`` on bad input."""
    return calculator.parse_all(text)


if __name__ == "__main__":
    print(evaluate(sys.argv[1] if len(sys.argv) > 1 else "1 + 2 * 3"))
