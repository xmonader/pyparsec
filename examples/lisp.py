"""S-expressions and a small Lisp interpreter: numbers, strings, symbols,
quoting, ``define``, ``lambda`` with closures, ``if``, ``let`` and recursion.

Run it: ``python examples/lisp.py "(define (fact n) (if (< n 2) 1 (* n (fact (- n 1))))) (fact 20)"``
"""

from __future__ import annotations

import operator
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import reduce
from typing import Any

from pyparsec import Forward, Lexer, Parser, char, regex

lex = Lexer(line_comment=";")


class Symbol(str):
    """A Lisp symbol (a ``str`` subclass, so it compares by name)."""

    __slots__ = ()


SExpr = Any  # int | float | str | Symbol | bool | list[SExpr]

number: Parser[SExpr] = regex(
    r"[+-]?(?:[0-9]+\.[0-9]*|\.?[0-9]+)(?:[eE][+-]?[0-9]+)?(?![^\s()'\"])", expected="number"
).map(lambda s: float(s) if any(c in s for c in ".eE") else int(s))
boolean: Parser[SExpr] = (regex(r"#t\b").result(True) | regex(r"#f\b").result(False)).label("boolean")
symbol: Parser[SExpr] = regex(r"[^\s()'\";]+", expected="symbol").map(Symbol)

sexpr: Forward[SExpr] = Forward()
lst = lex.parens(sexpr.many())
quoted = char("'").then(sexpr).map(lambda x: [Symbol("quote"), x])
sexpr.define(lex.lexeme(number | boolean | lex.string | symbol) | lst | lex.lexeme(quoted))

program: Parser[list[SExpr]] = lex.space.then(sexpr.many())


def read(text: str) -> list[SExpr]:
    """Parse source text into a list of expressions."""
    return program.parse_all(text)


# --- evaluation ---------------------------------------------------------------


@dataclass
class Env:
    vars: dict[str, Any] = field(default_factory=dict)
    outer: Env | None = None

    def find(self, name: str) -> Env:
        env: Env | None = self
        while env is not None:
            if name in env.vars:
                return env
            env = env.outer
        raise NameError(f"unbound symbol {name!r}")


@dataclass
class Lambda:
    params: list[str]
    body: list[SExpr]
    env: Env

    def bind(self, args: list[Any]) -> Env:
        if len(args) != len(self.params):
            raise TypeError(f"expected {len(self.params)} arguments, got {len(args)}")
        return Env(dict(zip(self.params, args, strict=True)), self.env)

    def __call__(self, *args: Any) -> Any:
        env = self.bind(list(args))
        result: Any = None
        for expr in self.body:
            result = evaluate(expr, env)
        return result


def _fold(op: Callable[[Any, Any], Any]) -> Callable[..., Any]:
    return lambda *xs: reduce(op, xs)


def global_env() -> Env:
    return Env(
        {
            "+": lambda *xs: sum(xs),
            "*": lambda *xs: reduce(operator.mul, xs, 1),
            "-": lambda x, *ys: -x if not ys else reduce(operator.sub, ys, x),
            "/": _fold(operator.truediv),
            "<": operator.lt,
            ">": operator.gt,
            "=": operator.eq,
            "<=": operator.le,
            ">=": operator.ge,
            "not": operator.not_,
            "list": lambda *xs: list(xs),
            "car": lambda xs: xs[0],
            "cdr": lambda xs: xs[1:],
            "cons": lambda x, xs: [x, *xs],
            "null?": lambda xs: xs == [],
            "length": len,
        }
    )


def evaluate(x: SExpr, env: Env) -> Any:  # noqa: PLR0912
    while True:  # loop instead of recursing for tail calls
        if isinstance(x, Symbol):
            return env.find(x).vars[x]
        if not isinstance(x, list):
            return x
        if not x:
            return []
        head, *args = x
        if head == "quote":
            return args[0]
        if head == "if":
            test, then, *alt = args
            x = then if evaluate(test, env) is not False else (alt[0] if alt else False)
            continue
        if head == "define":
            target, *body = args
            if isinstance(target, list):  # (define (f a b) body...)
                name, *params = target
                env.vars[name] = Lambda(list(params), body, env)
            else:
                env.vars[target] = evaluate(body[0], env)
            return None
        if head == "lambda":
            params, *body = args
            return Lambda(list(params), body, env)
        if head == "let":
            bindings, *body = args
            env = Env({name: evaluate(v, env) for name, v in bindings}, env)
            for expr in body[:-1]:
                evaluate(expr, env)
            x = body[-1]
            continue
        fn = evaluate(head, env)
        values = [evaluate(a, env) for a in args]
        if not isinstance(fn, Lambda):
            return fn(*values)
        # A call to a Lisp function: bind its arguments and keep looping on its
        # last expression, so tail calls run in constant Python stack.
        env = fn.bind(values)
        for expr in fn.body[:-1]:
            evaluate(expr, env)
        x = fn.body[-1]


def run(source: str) -> Any:
    """Evaluate every expression in ``source``; return the last value."""
    env = global_env()
    result: Any = None
    for expr in read(source):
        result = evaluate(expr, env)
    return result


if __name__ == "__main__":
    print(
        run(
            sys.argv[1]
            if len(sys.argv) > 1
            else "(define (fact n) (if (< n 2) 1 (* n (fact (- n 1))))) (fact 20)"
        )
    )
