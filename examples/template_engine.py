"""A small Jinja-like template engine: ``{{ expr }}`` with dotted names and
filters (``{{ user.name | upper }}``), ``{% if %}/{% elif %}/{% else %}``,
``{% for x in xs %}`` with ``loop.index``, and ``{# comments #}``.

Templates are parsed once into a tree and rendered many times. Mistakes such
as an unknown filter or a missing ``{% endif %}`` are reported with a position.

Run it: ``python examples/template_engine.py``
"""

from __future__ import annotations

import html
from collections.abc import Callable, Generator, Mapping
from dataclasses import dataclass
from typing import Any

from pyparsec import Forward, Lexer, Parser, chars, generate, identifier, regex, seq

lex = Lexer()

# --- the tree -----------------------------------------------------------------


@dataclass(frozen=True)
class Literal:
    text: str


@dataclass(frozen=True)
class Output:
    path: tuple[str, ...]
    filters: tuple[str, ...]


@dataclass(frozen=True)
class If:
    branches: tuple[tuple[Expr, tuple[Node, ...]], ...]
    otherwise: tuple[Node, ...]


@dataclass(frozen=True)
class For:
    var: str
    source: tuple[str, ...]
    body: tuple[Node, ...]


@dataclass(frozen=True)
class Name:
    path: tuple[str, ...]


@dataclass(frozen=True)
class Not:
    operand: Expr


@dataclass(frozen=True)
class Compare:
    left: Expr
    op: str
    right: Expr


Expr = Name | Not | Compare | str | int
Node = Literal | Output | If | For

# --- expressions --------------------------------------------------------------

ident = lex.identifier(reserved={"not", "in", "and", "or"})
path: Parser[tuple[str, ...]] = ident.sep_by1(chars(".")).map(tuple)
const: Parser[Expr] = lex.string | lex.integer
operand: Parser[Expr] = const | path.map(Name)
negation: Forward[Expr] = Forward()
negation.define(lex.keyword("not").then(negation).map(Not) | operand)
cmp_op = (
    lex.symbol("==")
    | lex.symbol("!=")
    | lex.symbol("<=")
    | lex.symbol(">=")
    | lex.symbol("<")
    | lex.symbol(">")
)
expr: Parser[Expr] = seq(negation, seq(cmp_op, negation).optional(None)).starmap(
    lambda left, rest: left if rest is None else Compare(left, rest[0], rest[1])
)

FILTERS: dict[str, Callable[[Any], Any]] = {
    "upper": lambda v: str(v).upper(),
    "lower": lambda v: str(v).lower(),
    "title": lambda v: str(v).title(),
    "length": len,
    "escape": lambda v: html.escape(str(v)),
    "trim": lambda v: str(v).strip(),
}

# --- tags ---------------------------------------------------------------------


def tag(name: str) -> Parser[str]:
    return chars("{%").then(lex.space).then(lex.keyword(name)).label(f"{{% {name} %}}")


close = chars("%}")  # keeps the whitespace after a tag, as Jinja does
text = regex(r"(?:[^{]|\{(?![{%#]))+", expected="text").map(Literal)
comment = regex(r"\{#[\s\S]*?#\}", expected="comment")
output: Parser[Node] = (
    seq(
        chars("{{").then(lex.space).then(path),
        lex.symbol("|")
        .then(lex.lexeme(identifier.filter(lambda f: f in FILTERS, "filter name")))
        .many()
        .map(tuple),
    )
    .skip(chars("}}"))
    .starmap(Output)
)

body: Forward[tuple[Node, ...]] = Forward()


@generate
def if_block() -> Generator[Parser[Any], Any, Node]:
    cond: Expr = yield tag("if").then(expr).skip(close)
    branches = [(cond, (yield body))]
    while True:
        elif_cond: Expr | None = yield tag("elif").then(expr).skip(close).optional(None)
        if elif_cond is None:
            break
        branches.append((elif_cond, (yield body)))
    otherwise: tuple[Node, ...] = yield tag("else").then(close).then(body).optional(())
    yield tag("endif").then(close)
    return If(tuple(branches), otherwise)


@generate
def for_block() -> Generator[Parser[Any], Any, Node]:
    var: str = yield tag("for").then(ident)
    source: tuple[str, ...] = yield lex.keyword("in").then(path).skip(close)
    inner: tuple[Node, ...] = yield body
    yield tag("endfor").then(close)
    return For(var, source, inner)


node: Parser[Node | None] = comment.result(None) | text | output | if_block | for_block
body.define(node.many().map(lambda ns: tuple(n for n in ns if n is not None)))

# --- rendering ----------------------------------------------------------------


def _lookup(ctx: Mapping[str, Any], dotted: tuple[str, ...]) -> Any:
    value: Any = ctx
    for part in dotted:
        value = value.get(part) if isinstance(value, Mapping) else getattr(value, part, None)
    return value


def _eval(e: Expr, ctx: Mapping[str, Any]) -> Any:
    match e:
        case Name(p):
            return _lookup(ctx, p)
        case Not(x):
            return not _eval(x, ctx)
        case Compare(a, op, b):
            x, y = _eval(a, ctx), _eval(b, ctx)
            return {
                "==": x == y,
                "!=": x != y,
                "<": x < y,
                ">": x > y,
                "<=": x <= y,
                ">=": x >= y,
            }[op]
        case _:
            return e


def _render(nodes: tuple[Node, ...], ctx: Mapping[str, Any], out: list[str]) -> None:
    for n in nodes:
        match n:
            case Literal(t):
                out.append(t)
            case Output(p, fs):
                value = _lookup(ctx, p)
                for f in fs:
                    value = FILTERS[f](value)
                out.append("" if value is None else str(value))
            case If(branches, otherwise):
                for cond, block in branches:
                    if _eval(cond, ctx):
                        _render(block, ctx, out)
                        break
                else:
                    _render(otherwise, ctx, out)
            case For(var, src, block):
                items = list(_lookup(ctx, src) or [])
                for i, item in enumerate(items):
                    loop = {"index": i + 1, "first": i == 0, "last": i == len(items) - 1}
                    _render(block, {**ctx, var: item, "loop": loop}, out)


class Template:
    def __init__(self, source: str) -> None:
        self.nodes: tuple[Node, ...] = body.parse_all(source)

    def render(self, **ctx: Any) -> str:
        out: list[str] = []
        _render(self.nodes, ctx, out)
        return "".join(out)


if __name__ == "__main__":
    t = Template(
        "Hello {{ user.name | title }}!\n"
        "{% if user.admin %}You are an admin.{% elif user.age >= 18 %}Welcome.{% else %}Hi kid.{% endif %}\n"
        "{# the list #}{% for item in items %}{{ loop.index }}. {{ item | upper }}\n{% endfor %}"
    )
    print(t.render(user={"name": "ada lovelace", "admin": False, "age": 36}, items=["tea", "cake"]))
