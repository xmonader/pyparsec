"""A tiny imperative language with an interpreter: numbers, strings, booleans,
variables, ``if``/``else``, ``while``, functions with ``return``, and ``print``.

    fn fib(n) { if n < 2 { return n; } return fib(n - 1) + fib(n - 2); }
    let i = 0;
    while i < 10 { print(fib(i)); i = i + 1; }

The parser builds an AST of dataclasses; every node remembers its source
offset so runtime errors can point at the line.

Run it: ``python examples/tiny_lang.py program.tiny``
"""

from __future__ import annotations

import operator
import sys
from collections.abc import Callable, Generator
from dataclasses import dataclass
from typing import Any

from pyparsec import (
    Forward,
    InfixL,
    InfixN,
    Lexer,
    Parser,
    Prefix,
    expression,
    generate,
    line_col,
    position,
    seq,
)

lex = Lexer(line_comment="//", block_comment=("/*", "*/"))
KEYWORDS = {"let", "fn", "if", "else", "while", "return", "print", "true", "false", "and", "or", "not"}
name = lex.identifier(reserved=KEYWORDS)

# --- AST ----------------------------------------------------------------------


@dataclass(frozen=True)
class Const:
    value: Any


@dataclass(frozen=True)
class Var:
    name: str
    pos: int


@dataclass(frozen=True)
class Call:
    fn: str
    args: tuple[Expr, ...]
    pos: int


@dataclass(frozen=True)
class Unary:
    op: Callable[[Any], Any]
    operand: Expr


@dataclass(frozen=True)
class Binary:
    op: Callable[[Any, Any], Any]
    left: Expr
    right: Expr


Expr = Const | Var | Call | Unary | Binary


@dataclass(frozen=True)
class Let:
    name: str
    value: Expr


@dataclass(frozen=True)
class Assign:
    name: str
    value: Expr
    pos: int


@dataclass(frozen=True)
class Print:
    value: Expr


@dataclass(frozen=True)
class If:
    cond: Expr
    then: tuple[Stmt, ...]
    otherwise: tuple[Stmt, ...]


@dataclass(frozen=True)
class While:
    cond: Expr
    body: tuple[Stmt, ...]


@dataclass(frozen=True)
class Return:
    value: Expr


@dataclass(frozen=True)
class FnDef:
    name: str
    params: tuple[str, ...]
    body: tuple[Stmt, ...]


@dataclass(frozen=True)
class ExprStmt:
    value: Expr


Stmt = Let | Assign | Print | If | While | Return | FnDef | ExprStmt

# --- expressions --------------------------------------------------------------

expr: Forward[Expr] = Forward()


def _bin(sym: str, fn: Callable[[Any, Any], Any], kw: bool = False) -> Parser[Callable[[Expr, Expr], Expr]]:
    tok = lex.keyword(sym) if kw else lex.symbol(sym)

    def make(a: Expr, b: Expr) -> Expr:
        return Binary(fn, a, b)

    return tok.result(make)


def _logic(sym: str, short: bool) -> Parser[Callable[[Expr, Expr], Expr]]:
    # and/or short-circuit, so they evaluate the right side lazily
    def make(a: Expr, b: Expr) -> Expr:
        return Call("__or__" if short else "__and__", (a, b), -1)

    return lex.keyword(sym).result(make)


literal: Parser[Expr] = (
    lex.number.map(Const)
    | lex.string.map(Const)
    | lex.keyword("true").result(Const(True))
    | lex.keyword("false").result(Const(False))
)
call_or_var: Parser[Expr] = seq(position, name, lex.parens(lex.comma_sep(expr)).optional(None)).starmap(
    lambda pos, n, args: Var(n, pos) if args is None else Call(n, tuple(args), pos)
)
atom: Parser[Expr] = (literal | call_or_var | lex.parens(expr)).label("expression")


def _neg(x: Expr) -> Expr:
    return Unary(operator.neg, x)


def _not(x: Expr) -> Expr:
    return Unary(operator.not_, x)


expr.define(
    expression(
        atom,
        [
            [Prefix(lex.symbol("-").result(_neg)), Prefix(lex.keyword("not").result(_not))],
            [
                InfixL(_bin("*", operator.mul)),
                InfixL(_bin("/", operator.truediv)),
                InfixL(_bin("%", operator.mod)),
            ],
            [InfixL(_bin("+", operator.add)), InfixL(_bin("-", operator.sub))],
            [
                InfixN(_bin("==", operator.eq)),
                InfixN(_bin("!=", operator.ne)),
                InfixN(_bin("<=", operator.le)),
                InfixN(_bin(">=", operator.ge)),
                InfixN(_bin("<", operator.lt)),
                InfixN(_bin(">", operator.gt)),
            ],
            [InfixL(_logic("and", False))],
            [InfixL(_logic("or", True))],
        ],
    )
)

# --- statements ---------------------------------------------------------------

stmt: Forward[Stmt] = Forward()
block: Parser[tuple[Stmt, ...]] = lex.braces(stmt.many()).map(tuple)
semi = lex.symbol(";")

let_stmt = seq(lex.keyword("let").then(name), lex.symbol("=").then(expr).skip(semi)).starmap(Let)
assign_stmt = seq(position, name.skip(lex.symbol("=")), expr.skip(semi)).starmap(
    lambda p, n, v: Assign(n, v, p)
)
print_stmt = lex.keyword("print").then(lex.parens(expr)).skip(semi).map(Print)
return_stmt = lex.keyword("return").then(expr).skip(semi).map(Return)
while_stmt = seq(lex.keyword("while").then(expr), block).starmap(While)
fn_def = seq(lex.keyword("fn").then(name), lex.parens(lex.comma_sep(name)).map(tuple), block).starmap(FnDef)
expr_stmt = expr.skip(semi).map(ExprStmt)


@generate
def if_stmt() -> Generator[Parser[Any], Any, Stmt]:
    cond: Expr = yield lex.keyword("if").then(expr)
    then: tuple[Stmt, ...] = yield block
    otherwise: tuple[Stmt, ...] = (
        yield lex.keyword("else").then(if_stmt.map(lambda s: (s,)) | block).optional(())
    )
    return If(cond, then, otherwise)


stmt.define(let_stmt | print_stmt | return_stmt | while_stmt | if_stmt | fn_def | assign_stmt | expr_stmt)
program: Parser[list[Stmt]] = lex.space.then(stmt.many())

# --- interpreter --------------------------------------------------------------


class TinyError(Exception):
    pass


class _Return(Exception):  # noqa: N818
    def __init__(self, value: Any) -> None:
        self.value = value


class Interpreter:
    def __init__(self, source: str, out: Callable[[str], None] = print) -> None:
        self.source = source
        self.out = out
        self.globals: dict[str, Any] = {}
        self.functions: dict[str, FnDef] = {}

    def error(self, pos: int, message: str) -> TinyError:
        line, col = line_col(self.source, pos)
        return TinyError(f"{line}:{col}: {message}")

    def run(self) -> None:
        self.exec_block(tuple(program.parse_all(self.source)), self.globals)

    def exec_block(self, stmts: tuple[Stmt, ...], env: dict[str, Any]) -> None:
        for s in stmts:
            self.exec(s, env)

    def exec(self, s: Stmt, env: dict[str, Any]) -> None:
        match s:
            case Let(n, v):
                env[n] = self.eval(v, env)
            case Assign(n, v, pos):
                if n not in env:
                    raise self.error(pos, f"assignment to undeclared variable {n!r}")
                env[n] = self.eval(v, env)
            case Print(v):
                value = self.eval(v, env)
                self.out(("true" if value else "false") if isinstance(value, bool) else str(value))
            case If(c, t, o):
                self.exec_block(t if self.eval(c, env) else o, env)
            case While(c, body):
                while self.eval(c, env):
                    self.exec_block(body, env)
            case Return(v):
                raise _Return(self.eval(v, env))
            case FnDef():
                self.functions[s.name] = s
            case ExprStmt(v):
                self.eval(v, env)

    def eval(self, e: Expr, env: dict[str, Any]) -> Any:
        match e:
            case Const(v):
                return v
            case Var(n, pos):
                if n in env:
                    return env[n]
                if n in self.globals:
                    return self.globals[n]
                raise self.error(pos, f"undefined variable {n!r}")
            case Unary(op, x):
                return op(self.eval(x, env))
            case Binary(op, a, b):
                return op(self.eval(a, env), self.eval(b, env))
            case Call("__and__", (a, b), _):
                return self.eval(a, env) and self.eval(b, env)
            case Call("__or__", (a, b), _):
                return self.eval(a, env) or self.eval(b, env)
            case Call(n, args, pos):
                fn = self.functions.get(n)
                if fn is None:
                    raise self.error(pos, f"undefined function {n!r}")
                if len(args) != len(fn.params):
                    raise self.error(pos, f"{n}() takes {len(fn.params)} arguments, got {len(args)}")
                local = dict(zip(fn.params, (self.eval(a, env) for a in args), strict=True))
                try:
                    self.exec_block(fn.body, local)
                except _Return as r:
                    return r.value
                return None
        raise AssertionError(e)  # pragma: no cover


def run(source: str) -> list[str]:
    """Run a program and return what it printed."""
    lines: list[str] = []
    Interpreter(source, lines.append).run()
    return lines


DEMO = """
// Fibonacci numbers and FizzBuzz
fn fib(n) { if n < 2 { return n; } return fib(n - 1) + fib(n - 2); }
let i = 1;
while i <= 15 {
    if i % 15 == 0 { print("FizzBuzz"); }
    else if i % 3 == 0 { print("Fizz"); }
    else if i % 5 == 0 { print("Buzz"); }
    else { print(fib(i)); }
    i = i + 1;
}
"""

if __name__ == "__main__":
    source = open(sys.argv[1]).read() if len(sys.argv) > 1 else DEMO  # noqa: SIM115
    for out_line in run(source):
        print(out_line)
