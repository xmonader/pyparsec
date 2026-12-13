"""``SELECT`` statements: columns with aliases and aggregates, ``FROM`` with
``JOIN ... ON``, ``WHERE`` with ``AND``/``OR``/``NOT``, ``IN``, ``LIKE``,
``IS NULL`` and ``BETWEEN``, ``GROUP BY``, ``ORDER BY ... DESC`` and ``LIMIT``.
Keywords are case-insensitive. The result is an AST; ``execute`` runs it over
lists of dicts.

Run it: ``python examples/sql_select.py "select name from users where age >= 18 order by name"``
"""

from __future__ import annotations

import operator
import re
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from pyparsec import (
    Forward,
    InfixL,
    InfixN,
    Lexer,
    Parser,
    Prefix,
    expression,
    regex,
    seq,
)

lex = Lexer(line_comment="--")
RESERVED = {
    "select", "from", "where", "and", "or", "not", "as", "join", "inner", "left", "on", "group", "order",
    "by", "asc", "desc", "limit", "in", "like", "is", "null", "between", "true", "false", "distinct",
}  # fmt: skip


def kw(word: str) -> Parser[str]:
    """A case-insensitive keyword."""
    return lex.lexeme(regex(rf"(?i:{word})(?!\w)", expected=word.upper()))


ident: Parser[str] = lex.lexeme(
    regex(r"[A-Za-z_]\w*", expected="name").filter(lambda s: s.lower() not in RESERVED, "name")
    | regex(r'"([^"]+)"', group=1, expected="quoted name")
)

# --- expressions --------------------------------------------------------------


@dataclass(frozen=True)
class Col:
    table: str | None
    name: str


@dataclass(frozen=True)
class Lit:
    value: Any


@dataclass(frozen=True)
class Func:
    name: str
    args: tuple[Expr, ...]  # () for COUNT(*)


@dataclass(frozen=True)
class Op:
    name: str
    args: tuple[Expr, ...]


Expr = Col | Lit | Func | Op

expr: Forward[Expr] = Forward()

string_lit = lex.lexeme(regex(r"'((?:[^']|'')*)'", group=1, expected="string")).map(
    lambda s: s.replace("''", "'")
)
literal: Parser[Expr] = (
    lex.number.map(Lit)
    | string_lit.map(Lit)
    | kw("null").result(Lit(None))
    | kw("true").result(Lit(True))
    | kw("false").result(Lit(False))
)
column: Parser[Expr] = seq(ident, (lex.symbol(".").then(ident)).optional(None)).starmap(
    lambda a, b: Col(None, a) if b is None else Col(a, b)
)
func: Parser[Expr] = seq(
    lex.lexeme(regex(r"(?i:count|sum|avg|min|max)(?=\s*\()", expected="function")).map(str.lower),
    lex.parens(lex.symbol("*").result(()) | lex.comma_sep(expr).map(tuple)),
).starmap(Func)
atom: Parser[Expr] = (literal | func | column | lex.parens(expr)).label("expression")


def _op(name: str) -> Callable[[Expr, Expr], Expr]:
    return lambda a, b: Op(name, (a, b))


def _not(x: Expr) -> Expr:
    return Op("not", (x,))


cmp_ops = [
    InfixN(lex.symbol(s).result(_op(n)))
    for s, n in (("<=", "<="), (">=", ">="), ("<>", "!="), ("!=", "!="), ("=", "="), ("<", "<"), (">", ">"))
]

# Postfix-style predicates: x IN (...), x LIKE 'a%', x IS [NOT] NULL, x BETWEEN a AND b
in_list = seq(kw("not").optional(None), kw("in").then(lex.parens(lex.comma_sep(expr)))).map(
    lambda t: lambda x: Op("not in" if t[0] else "in", (x, *t[1]))
)
like = seq(kw("not").optional(None), kw("like").then(atom)).map(
    lambda t: lambda x: Op("not like" if t[0] else "like", (x, t[1]))
)
is_null = seq(kw("is"), kw("not").optional(None), kw("null")).map(
    lambda t: lambda x: Op("is not null" if t[1] else "is null", (x,))
)
between = seq(kw("between").then(atom), kw("and").then(atom)).map(
    lambda t: lambda x: Op("between", (x, t[0], t[1]))
)
arith: Parser[Expr] = expression(
    atom,
    [
        [Prefix(lex.symbol("-").result(lambda x: Op("neg", (x,))))],
        [InfixL(lex.symbol("*").result(_op("*"))), InfixL(lex.symbol("/").result(_op("/")))],
        [InfixL(lex.symbol("+").result(_op("+"))), InfixL(lex.symbol("-").result(_op("-")))],
    ],
)
predicate: Parser[Expr] = seq(arith, (in_list | like | is_null | between).optional(None)).starmap(
    lambda x, post: x if post is None else post(x)
)
expr.define(
    expression(
        predicate,
        [
            cmp_ops,
            [Prefix(kw("not").result(_not))],
            [InfixL(kw("and").result(_op("and")))],
            [InfixL(kw("or").result(_op("or")))],
        ],
    )
)

# --- statement ----------------------------------------------------------------


@dataclass(frozen=True)
class SelectItem:
    expr: Expr | None  # None for *
    alias: str | None


@dataclass(frozen=True)
class Join:
    kind: str
    table: str
    alias: str | None
    on: Expr


@dataclass(frozen=True)
class Select:
    distinct: bool
    items: tuple[SelectItem, ...]
    table: str
    alias: str | None
    joins: tuple[Join, ...] = ()
    where: Expr | None = None
    group_by: tuple[Expr, ...] = ()
    order_by: tuple[tuple[Expr, bool], ...] = ()  # (expr, descending)
    limit: int | None = None
    columns: tuple[str, ...] = field(default=(), compare=False)


alias = (kw("as").optional(None).then(ident)).optional(None)
select_item = lex.symbol("*").result(SelectItem(None, None)) | seq(expr, alias).starmap(SelectItem)
table_ref = seq(ident, alias)
join = seq(
    (kw("left").result("left") | kw("inner").optional(None).result("inner")).skip(kw("join")),
    table_ref,
    kw("on").then(expr),
).starmap(lambda kind, t, on: Join(kind, t[0], t[1], on))
order_item = seq(expr, (kw("desc").result(True) | kw("asc").result(False)).optional(False))

select: Parser[Select] = (
    seq(
        kw("select").then(kw("distinct").result(True).optional(False)),
        select_item.sep_by1(lex.symbol(",")).map(tuple),
        kw("from").then(table_ref),
        join.many().map(tuple),
        kw("where").then(expr).optional(None),
        (kw("group").then(kw("by")).then(expr.sep_by1(lex.symbol(",")))).map(tuple).optional(()),
        (kw("order").then(kw("by")).then(order_item.sep_by1(lex.symbol(",")))).map(tuple).optional(()),
        kw("limit").then(lex.integer).optional(None),
    )
    .starmap(
        lambda d, items, t, joins, where, group, order, limit: Select(
            d, items, t[0], t[1], joins, where, group, order, limit
        )
    )
    .skip(lex.symbol(";").optional())
)
statement: Parser[Select] = lex.space.then(select)


def parse_select(sql: str) -> Select:
    return statement.parse_all(sql)


# --- a tiny executor ------------------------------------------------------------

Row = dict[str, Any]
_BIN: dict[str, Callable[[Any, Any], Any]] = {
    "=": operator.eq, "!=": operator.ne, "<": operator.lt, ">": operator.gt, "<=": operator.le,
    ">=": operator.ge, "+": operator.add, "-": operator.sub, "*": operator.mul, "/": operator.truediv,
}  # fmt: skip


def _like(value: Any, pattern: Any) -> bool:
    rx = "".join(".*" if c == "%" else "." if c == "_" else re.escape(c) for c in str(pattern))
    return value is not None and re.fullmatch(rx, str(value), re.S) is not None


def _get(row: Row, c: Col) -> Any:
    if c.table is not None:
        return row.get(f"{c.table}.{c.name}")
    if c.name in row:
        return row[c.name]
    matches = [v for k, v in row.items() if k.endswith("." + c.name)]
    return matches[0] if len(matches) == 1 else None


def evaluate(e: Expr, row: Row, group: list[Row] | None = None) -> Any:  # noqa: PLR0912
    match e:
        case Lit(v):
            return v
        case Col():
            return _get(row, e)
        case Func(name, args):
            rows = group if group is not None else [row]
            if not args:
                return len(rows)
            values = [v for r in rows if (v := evaluate(args[0], r)) is not None]
            if name == "count":
                return len(values)
            if not values:
                return None
            if name == "sum":
                return sum(values)
            if name == "avg":
                return sum(values) / len(values)
            return min(values) if name == "min" else max(values)
        case Op(name, args):
            vals = [evaluate(a, row, group) for a in args]
            match name:
                case "and" | "or":  # SQL's three-valued logic: NULL means "unknown"
                    truths = {None if v is None else bool(v) for v in vals}
                    decisive = name == "or"  # True decides OR, False decides AND
                    if decisive in truths:
                        return decisive
                    return None if None in truths else not decisive
                case "is null":
                    return vals[0] is None
                case "is not null":
                    return vals[0] is not None
            if None in vals:
                return None
            match name:
                case "not":
                    return not vals[0]
                case "neg":
                    return -vals[0]
                case "in" | "not in":
                    return (vals[0] in vals[1:]) == (name == "in")
                case "like" | "not like":
                    return _like(vals[0], vals[1]) == (name == "like")
                case "between":
                    return vals[1] <= vals[0] <= vals[2]
                case _:
                    return _BIN[name](vals[0], vals[1])
    raise AssertionError(e)  # pragma: no cover


def execute(sql: str, tables: dict[str, list[Row]]) -> list[Row]:  # noqa: PLR0912
    q = parse_select(sql)
    name = q.alias or q.table
    rows: list[Row] = [{f"{name}.{k}": v for k, v in r.items()} for r in tables[q.table]]
    for j in q.joins:
        jname = j.alias or j.table
        joined: list[Row] = []
        for r in rows:
            hits = [{**r, **{f"{jname}.{k}": v for k, v in o.items()}} for o in tables[j.table]]
            hits = [h for h in hits if evaluate(j.on, h)]
            if not hits and j.kind == "left":
                hits = [
                    {**r, **{f"{jname}.{k}": None for k in (tables[j.table][0] if tables[j.table] else {})}}
                ]
            joined.extend(hits)
        rows = joined
    if q.where is not None:
        rows = [r for r in rows if evaluate(q.where, r)]
    groups: list[tuple[Row, list[Row] | None]]
    has_agg = any(isinstance(i.expr, Func) for i in q.items)
    if q.group_by or has_agg:
        buckets: dict[tuple[Any, ...], list[Row]] = {}
        for r in rows:
            buckets.setdefault(tuple(evaluate(g, r) for g in q.group_by), []).append(r)
        groups = [(rs[0] if rs else {}, rs) for rs in buckets.values()] or [({}, [])]
    else:
        groups = [(r, None) for r in rows]
    if q.order_by:
        for key_expr, desc in reversed(q.order_by):

            def sort_key(g: tuple[Row, list[Row] | None], e: Expr = key_expr) -> tuple[bool, Any]:
                v = evaluate(e, g[0], g[1])
                return (v is None, v)

            groups.sort(key=sort_key, reverse=desc)
    out: list[Row] = []
    for r, g in groups:
        result: Row = {}
        for item in q.items:
            if item.expr is None:
                result.update({k.split(".", 1)[1]: v for k, v in r.items()})
            else:
                label = item.alias or _label(item.expr)
                result[label] = evaluate(item.expr, r, g)
        if not q.distinct or result not in out:
            out.append(result)
    return out[: q.limit] if q.limit is not None else out


def _label(e: Expr) -> str:
    match e:
        case Col(_, n):
            return n
        case Func(n, args):
            return f"{n}({_label(args[0]) if args else '*'})"
        case _:
            return "?column?"


if __name__ == "__main__":
    data = {
        "users": [
            {"id": 1, "name": "Ada", "age": 36},
            {"id": 2, "name": "Linus", "age": 17},
            {"id": 3, "name": "Grace", "age": 85},
        ]
    }
    for row in execute(
        sys.argv[1] if len(sys.argv) > 1 else "select name from users where age >= 18 order by name", data
    ):
        print(row)
