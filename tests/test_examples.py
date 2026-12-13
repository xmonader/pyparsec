from __future__ import annotations

import pytest
from arithmetic import evaluate
from ini_parser import parse_ini
from json_parser import loads
from uuid_parser import parse_uuid

from pyparsec import ParseError


def test_json_document() -> None:
    doc = '{"name": "pyparsec", "tags": ["a", "b"], "n": -1.5e2, "ok": true, "none": null, "o": {}}'
    assert loads(doc) == {
        "name": "pyparsec",
        "tags": ["a", "b"],
        "n": -150.0,
        "ok": True,
        "none": None,
        "o": {},
    }


def test_json_escapes() -> None:
    assert loads(r'"a\"b\\c\/d\b\f\n\r\té😀"') == 'a"b\\c/d\b\f\n\r\té\U0001f600'
    assert loads(r'"\ud800x"') == "\ud800x"


def test_json_errors_have_positions() -> None:
    with pytest.raises(ParseError) as info:
        loads('{"a": [1, 2,, 3]}')
    assert (info.value.line, info.value.column) == (1, 13)
    assert info.value.expected == ("JSON value",)
    with pytest.raises(ParseError) as info2:
        loads("[1,\n 2\n x]")
    assert (info2.value.line, info2.value.column) == (3, 2)
    assert info2.value.expected == ("','", "']'")


def test_json_rejects_trailing_garbage() -> None:
    with pytest.raises(ParseError):
        loads("[1] x")


def test_arithmetic() -> None:
    assert evaluate("1 + 2 * 3") == 7
    assert evaluate("2 * (3 + 4) - 2 ^ 3 ^ 2") == -498
    assert evaluate("10 - 3 - 2") == 5
    assert evaluate("-2 ^ 2") == -4
    assert evaluate(" 7 / 2 ") == 3.5


def test_arithmetic_error() -> None:
    with pytest.raises(ParseError) as info:
        evaluate("1 + (2 * 3")
    assert info.value.column == 11
    assert "')'" in info.value.expected


def test_uuid() -> None:
    assert parse_uuid("db9674c4-72a9-4ab9-9ddd-1d641a37cde4") == [
        "db9674c4",
        "72a9",
        "4ab9",
        "9ddd",
        "1d641a37cde4",
    ]
    with pytest.raises(ParseError) as info:
        parse_uuid("db9674c4-72a9-4ab9-9ddd")
    assert info.value.expected == ("'-'",)


def test_ini() -> None:
    text = "; top comment\n[server]\nhost = example.org\nport=8080\n\n[client]\n# note\nretries = 3 \n"
    assert parse_ini(text) == {
        "server": {"host": "example.org", "port": "8080"},
        "client": {"retries": "3"},
    }


def test_ini_error() -> None:
    with pytest.raises(ParseError) as info:
        parse_ini("[server\nhost=x\n")
    assert (info.value.line, info.value.column) == (1, 8)
