"""A search-box query language, like the ones in issue trackers and mail apps:

    status:open AND (label:bug OR label:"needs triage") -author:bot "exact phrase" size:>10

Words next to each other mean AND; ``OR``, ``AND`` and ``NOT``/``-`` combine
terms; ``field:value`` matches a field, with ``>``, ``<``, ``>=`` and ``<=``
for numbers. ``compile_query`` turns the AST into a Python predicate.

Run it: ``python examples/search_query.py 'label:bug -status:closed'``
"""

from __future__ import annotations

import operator
import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from pyparsec import Forward, InfixL, Lexer, Parser, Prefix, chars, choice, expression, pure, regex, seq

lex = Lexer()


@dataclass(frozen=True)
class Text:
    """A bare word or quoted phrase, matched against every field."""

    value: str


@dataclass(frozen=True)
class Field:
    name: str
    op: str
    value: str


@dataclass(frozen=True)
class Not:
    operand: Query


@dataclass(frozen=True)
class And:
    left: Query
    right: Query


@dataclass(frozen=True)
class Or:
    left: Query
    right: Query


Query = Text | Field | Not | And | Or

RESERVED = {"AND", "OR", "NOT"}
bare = regex(r"[^\s():\"]+", expected="word").filter(lambda w: w not in RESERVED, "word")
value = lex.lexeme(regex(r'"([^"]*)"', group=1, expected="phrase") | regex(r"[^\s()\"]+", expected="value"))
comparison = choice([chars(op) for op in (">=", "<=", ">", "<")]).optional("=")

field: Parser[Query] = seq(regex(r"[A-Za-z_][\w.]*").skip(chars(":")), comparison, value).starmap(Field)
text: Parser[Query] = lex.lexeme(regex(r'"([^"]*)"', group=1, expected="phrase") | bare).map(Text)

query: Forward[Query] = Forward()
atom: Parser[Query] = (field | text | lex.parens(query)).label("search term")

# NOT binds tightest, then implicit AND (juxtaposition) and explicit AND, then OR.
negate = (lex.keyword("NOT") | lex.symbol("-")).result(Not)
implicit_and = pure(And)  # consumes nothing: two terms side by side mean AND
query.define(
    expression(
        atom,
        [
            [Prefix(negate)],
            [InfixL(lex.keyword("AND").result(And)), InfixL(implicit_and)],
            [InfixL(lex.keyword("OR").result(Or))],
        ],
    )
)
search: Parser[Query] = lex.space.then(query)

Record = Mapping[str, object]
_CMP: dict[str, Callable[[float, float], bool]] = {
    ">": operator.gt,
    "<": operator.lt,
    ">=": operator.ge,
    "<=": operator.le,
}


def compile_query(q: Query) -> Callable[[Record], bool]:
    match q:
        case Text(v):
            needle = v.lower()
            return lambda r: any(needle in str(x).lower() for x in r.values())
        case Field(name, "=", v):
            want = v.lower()
            return lambda r: _field_values(r, name, want)
        case Field(name, op, v):
            cmp, limit = _CMP[op], float(v)

            def compare(r: Record) -> bool:
                x = r.get(name)
                return isinstance(x, int | float) and cmp(float(x), limit)

            return compare
        case Not(x):
            f = compile_query(x)
            return lambda r: not f(r)
        case And(a, b):
            fa, fb = compile_query(a), compile_query(b)
            return lambda r: fa(r) and fb(r)
        case Or(a, b):
            fa, fb = compile_query(a), compile_query(b)
            return lambda r: fa(r) or fb(r)
    raise AssertionError(q)  # pragma: no cover


def _field_values(r: Record, name: str, want: str) -> bool:
    got = r.get(name)
    items = got if isinstance(got, list | tuple | set) else [got]
    return any(str(x).lower() == want for x in items if x is not None)


def parse_query(text: str) -> Query:
    return search.parse_all(text)


if __name__ == "__main__":
    issues = [
        {"title": "Crash on start", "status": "open", "label": ["bug"], "size": 12},
        {"title": "Add dark mode", "status": "open", "label": ["feature"], "size": 3},
        {"title": "Typo in docs", "status": "closed", "label": ["bug", "docs"], "size": 1},
    ]
    q = compile_query(parse_query(sys.argv[1] if len(sys.argv) > 1 else "label:bug -status:closed"))
    for issue in issues:
        if q(issue):
            print(issue["title"])
