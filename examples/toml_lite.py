"""A TOML subset: tables, dotted keys, arrays of tables, strings (basic,
literal, multi-line), integers with ``_``, hex/octal/binary, floats, booleans,
dates, arrays and inline tables. Checked against ``tomllib`` in the tests.

Run it: ``python examples/toml_lite.py < pyproject.toml``
"""

from __future__ import annotations

import sys
from datetime import date, datetime
from typing import Any

from pyparsec import Forward, Parser, char, chars, choice, regex, seq

ws = regex(r"[ \t]*")
comment = regex(r"#[^\n]*")
nl = regex(r"[ \t]*(?:#[^\n]*)?\r?\n", expected="newline")
blank = regex(r"(?:[ \t]*(?:#[^\n]*)?\r?\n)*")
array_ws = regex(r"(?:\s|#[^\n]*)*")

# --- values -----------------------------------------------------------------

_SIMPLE = {"b": "\b", "t": "\t", "n": "\n", "f": "\f", "r": "\r", '"': '"', "\\": "\\"}


def _unescape(code: str) -> str:
    if code[0] in "uU":
        return chr(int(code[1:], 16))
    if code in _SIMPLE:
        return _SIMPLE[code]
    return ""  # a backslash at the end of a line trims the newline and indentation


escape = char("\\").then(
    regex(r'[btnfr"\\]|u[0-9A-Fa-f]{4}|U[0-9A-Fa-f]{8}', expected="escape").map(_unescape)
)
line_escape = char("\\").then(regex(r"[ \t]*\r?\n\s*")).result("")
ml_basic = (
    (regex(r'[^"\\]+') | escape | line_escape | regex(r'"{1,2}(?!")'))
    .many()
    .join()
    .between(chars('"""').skip(regex(r"\r?\n").optional()), chars('"""'))
)
ml_literal = regex(r"'''\n?([\s\S]*?)'''", group=1, expected="string")
basic = (regex(r'[^"\\\n]+') | escape).many().join().between(char('"'), char('"'))
literal = regex(r"'([^'\n]*)'", group=1, expected="string")
string: Parser[str] = ml_basic | ml_literal | basic | literal

boolean = chars("true").result(True) | chars("false").result(False)
special_float = regex(r"[+-]?(?:inf|nan)").map(float)


def _radix(prefix: str, digit_class: str, base: int) -> Parser[int]:
    return regex(rf"0{prefix}[{digit_class}](?:_?[{digit_class}])*").map(
        lambda s: int(s[2:].replace("_", ""), base)
    )


radix_int = choice([_radix("x", "0-9A-Fa-f", 16), _radix("o", "0-7", 8), _radix("b", "01", 2)])
num = r"[+-]?(?:0|[1-9](?:_?[0-9])*)"
float_ = (
    regex(num + r"(?:\.[0-9](?:_?[0-9])*)?(?:[eE][+-]?[0-9](?:_?[0-9])*)?")
    .filter(lambda s: any(c in s for c in ".eE"), "float")
    .map(lambda s: float(s.replace("_", "")))
)
integer = regex(num).map(lambda s: int(s.replace("_", "")))
datetime_ = regex(r"\d{4}-\d{2}-\d{2}[Tt ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:[Zz]|[+-]\d{2}:\d{2})?").map(
    lambda s: datetime.fromisoformat(s.replace("z", "Z").replace("t", "T"))
)
date_ = regex(r"\d{4}-\d{2}-\d{2}").map(date.fromisoformat)

value: Forward[Any] = Forward()
array = (
    (array_ws.then(value).skip(array_ws)).sep_end_by(char(",")).between(char("["), array_ws.then(char("]")))
)

bare_key = regex(r"[A-Za-z0-9_-]+", expected="key")
key_part = bare_key | basic | literal
dotted_key: Parser[list[str]] = (ws.then(key_part).skip(ws)).sep_by1(char("."))
key_value = seq(dotted_key.skip(char("=")).skip(ws), value)


def _nest(pairs: list[tuple[list[str], Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for keys, v in pairs:
        _assign(out, keys, v)
    return out


inline_table = (
    (ws.then(key_value).skip(ws)).sep_by(char(",")).between(char("{"), ws.then(char("}"))).map(_nest)
)

value.define(
    (
        string
        | boolean
        | datetime_
        | date_
        | special_float
        | radix_int
        | float_
        | integer
        | array
        | inline_table
    ).label("value")
)

# --- document ---------------------------------------------------------------

table_header = dotted_key.between(char("["), char("]")).map(lambda k: ("table", k))
array_header = dotted_key.between(chars("[["), chars("]]")).map(lambda k: ("array", k))
line = (array_header | table_header | key_value.map(lambda kv: ("kv", kv))).skip(
    nl | regex(r"[ \t]*(?:#[^\n]*)?\Z")
)
document: Parser[list[tuple[str, Any]]] = blank.then(ws.then(line).skip(blank).many())


def _assign(table: dict[str, Any], keys: list[str], v: Any) -> None:
    *parents, last = keys
    for k in parents:
        table = table.setdefault(k, {})
    if last in table:
        raise ValueError(f"key {'.'.join(keys)!r} defined twice")
    table[last] = v


def loads(text: str) -> dict[str, Any]:
    root: dict[str, Any] = {}
    current = root
    for kind, payload in document.parse_all(text):
        if kind == "kv":
            keys, v = payload
            _assign(current, keys, v)
            continue
        target = root
        *parents, last = payload
        for k in parents:
            nxt = target.setdefault(k, {})
            target = nxt[-1] if isinstance(nxt, list) else nxt
        if kind == "table":
            current = target.setdefault(last, {})
        else:
            current = {}
            target.setdefault(last, []).append(current)
    return root


if __name__ == "__main__":
    import pprint

    pprint.pprint(loads(sys.stdin.read()))
