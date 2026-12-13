"""pyparsec 0.x usage that still works the same way in 1.x."""

from __future__ import annotations

import string

import pyparsec.pyparsec as legacy
from pyparsec import (
    Nothing,
    Right,
    char,
    chars,
    letters,
    many,
    many1,
    optionally,
    parse_string,
    run_parser,
    sep_by,
    until,
    whitespace,
    word,
)


def test_legacy_module_reexports_everything() -> None:
    import pyparsec

    for name in pyparsec.__all__:
        assert getattr(legacy, name) is getattr(pyparsec, name)


def test_basic_calls() -> None:
    aparser = char("a")
    assert aparser("abc") == Right("a", "bc")
    assert aparser.parse("abc").unwrap() == ("a", "bc")
    res = run_parser(aparser, "abc")
    assert isinstance(res, Right)
    assert res.val == ("a", "bc")


def test_greeting_example() -> None:
    sentp = letters >> char(",") >> many(whitespace) >> letters >> optionally(char("!"))
    assert sentp.parse("Hello, World!") == Right(["Hello", ",", " ", "World", "!"], "")


def test_transform_example() -> None:
    sentp = (
        letters.map(lambda s: "".join(s).upper())
        >> char(",")
        >> many(whitespace)
        >> letters
        >> optionally(char("!"))
    )
    assert sentp.parse("Hello, World!") == Right(["HELLO", ",", " ", "World", "!"], "")


def test_suppress_example() -> None:
    sentp = (
        letters.map(lambda s: "".join(s).upper())
        >> char(",").suppress()
        >> many(whitespace).suppress()
        >> letters
        >> optionally(char("!")).suppress()
    )
    assert sentp.parse("Hello, World!") == Right(["HELLO", "World"], "")


def test_sep_by_example() -> None:
    adigitlist = sep_by(whitespace.suppress(), many1(char("1") | char("2")).map("".join))
    assert run_parser(adigitlist, "1 2 12") == Right(["1", "2", "12"], "")


def test_until_example() -> None:
    ifstmt = chars("IF") >> many1(word | whitespace) << until(char(":")) >> char(":")
    assert ifstmt.parse_all("IF x is ok:") == ["IF", " ", "x", " ", "is", " ", "ok", ":"]


def test_optional_and_string_examples() -> None:
    aquestion = char("a") >> optionally(char("?"))
    assert aquestion.parse("a").unwrap() == (["a", Nothing()], "")
    ab_cd = parse_string("ab") >> many1(whitespace).suppress() >> parse_string("cd")
    assert ab_cd.parse("ab cd").unwrap() == (["ab", "cd"], "")
    lower = many1(char("a") | char("b")).map("".join)
    assert lower.parse("abA") == Right("ab", "A")
    assert string.ascii_lowercase  # 1.x does not re-export the string module


def test_utilities() -> None:
    from pyparsec import compose, flatten, foldl, parse_zero_or_more

    assert compose(lambda x, y: x + y, str)(1, 2) == "3"
    assert flatten([1, [2, 3], "ab", [[4]]]) == [1, 2, 3, "ab", [4]]
    assert foldl(lambda acc, x: acc + x, [1, 2, 3], 0) == 6
    assert parse_zero_or_more(char("a"), "aab") == (["a", "a"], "b")
