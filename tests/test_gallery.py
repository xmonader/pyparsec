"""Tests for every example grammar in examples/ (beyond the original four)."""

from __future__ import annotations

import csv
import io
import random
import re
import shlex
import subprocess
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pyparsec import ParseError

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


# --- every example runs as a script -------------------------------------------


@pytest.mark.parametrize("script", sorted(p.name for p in EXAMPLES.glob("*.py")))
def test_example_runs(script: str) -> None:
    stdin = {
        "json_parser.py": '{"a": [1, 2]}',
        "csv_parser.py": 'a,b\n1,"x, y"\n',
        "dotenv.py": "A=1\n",
        "ini_parser.py": "[s]\nk = v\n",
        "access_log.py": '1.2.3.4 - - [10/Oct/2000:13:55:36 -0700] "GET / HTTP/1.0" 200 5 "-" "ua"\n',
        "http_request.py": "GET / HTTP/1.1\r\nHost: x\r\n\r\n",
        "markdown_lite.py": "# Hi\n\ntext\n",
        "toml_lite.py": "a = 1\n",
        "indentation.py": "a:\n  - 1\n",
    }.get(script, "")
    out = subprocess.run(
        [sys.executable, str(EXAMPLES / script)],
        input=stdin.encode(),  # bytes, so line ends reach the script unchanged on Windows
        capture_output=True,
        timeout=60,
        check=False,
    )
    assert out.returncode == 0, out.stderr.decode(errors="replace")
    assert out.stdout.strip()


# --- csv ----------------------------------------------------------------------


def test_csv() -> None:
    from csv_parser import read_csv, read_dicts

    assert read_csv('a,b,c\r\n1,"two, 2","say ""hi"""\n"multi\nline",,\n') == [
        ["a", "b", "c"],
        ["1", "two, 2", 'say "hi"'],
        ["multi\nline", "", ""],
    ]
    assert read_csv("") == []
    assert read_csv("x") == [["x"]]
    assert read_dicts("name,age\nAda,36\n") == [{"name": "Ada", "age": "36"}]
    assert read_dicts("") == []
    with pytest.raises(ParseError):
        read_csv('a,"unterminated\n')


@given(
    st.lists(
        st.lists(st.text(alphabet='ab ,"\n', max_size=6), min_size=1, max_size=4), min_size=1, max_size=5
    )
)
def test_csv_round_trip(rows: list[list[str]]) -> None:
    # No bare "\r": Python 3.10's csv writer leaves it unquoted, which no reader can round-trip.
    from csv_parser import read_csv

    buf = io.StringIO()
    csv.writer(buf, lineterminator="\n", quoting=csv.QUOTE_MINIMAL).writerows(rows)
    text = buf.getvalue()
    expected = list(csv.reader(io.StringIO(text, newline="")))
    assert read_csv(text) == expected


# --- dotenv -------------------------------------------------------------------


def test_dotenv() -> None:
    from dotenv import load

    text = (
        "# config\n\n"
        "export HOST=example.com\n"
        "PORT = 8080  # inline comment\n"
        "URL=http://${HOST}:$PORT/x\n"
        "LITERAL='$HOST stays'\n"
        'QUOTED="line1\\nline2 ${HOME}"\n'
        "EMPTY=\n"
    )
    assert load(text, {"HOME": "/home/ada"}) == {
        "HOST": "example.com",
        "PORT": "8080",
        "URL": "http://example.com:8080/x",
        "LITERAL": "$HOST stays",
        "QUOTED": "line1\nline2 /home/ada",
        "EMPTY": "",
    }
    with pytest.raises(ParseError):
        load("1BAD=x\n")


# --- roman numerals -------------------------------------------------------------


@given(st.integers(1, 3999))
def test_roman_round_trip(n: int) -> None:
    from roman_numerals import from_roman, to_roman

    assert from_roman(to_roman(n)) == n


@pytest.mark.parametrize("bad", ["IIII", "IC", "VX", "MMMM", "", "ABC", "IIX"])
def test_roman_rejects(bad: str) -> None:
    from roman_numerals import from_roman

    with pytest.raises(ParseError):
        from_roman(bad)


def test_to_roman_range() -> None:
    from roman_numerals import to_roman

    with pytest.raises(ValueError, match="1 to 3999"):
        to_roman(0)


# --- semver ---------------------------------------------------------------------


def test_semver_parse_and_order() -> None:
    from semver import parse_version

    v = parse_version("1.2.3-rc.1+build.5")
    assert (v.major, v.minor, v.patch, v.pre, v.build) == (1, 2, 3, ("rc", 1), ("build", "5"))
    assert str(v) == "1.2.3-rc.1+build.5"
    order = [
        "1.0.0-alpha",
        "1.0.0-alpha.1",
        "1.0.0-alpha.beta",
        "1.0.0-beta",
        "1.0.0-beta.2",
        "1.0.0-beta.11",
        "1.0.0-rc.1",
        "1.0.0",
        "1.0.1",
        "1.10.0",
        "2.0.0",
    ]
    versions = [parse_version(s) for s in order]
    shuffled = versions[:]
    random.Random(1).shuffle(shuffled)
    assert sorted(shuffled) == versions
    assert parse_version("1.0.0+a") == parse_version("1.0.0+b")
    assert parse_version("1.0.0").__lt__(object()) is NotImplemented
    for bad in ["1.2", "01.2.3", "1.2.3-", "1.2.3+"]:
        with pytest.raises(ParseError):
            parse_version(bad)


@pytest.mark.parametrize(
    ("version", "rng", "ok"),
    [
        ("1.4.0", "^1.2.0", True),
        ("2.0.0", "^1.2.0", False),
        ("0.2.5", "^0.2.3", True),
        ("0.3.0", "^0.2.3", False),
        ("0.0.3", "^0.0.3", True),
        ("0.0.4", "^0.0.3", False),
        ("0.9.0", "^0", True),
        ("1.2.9", "~1.2.3", True),
        ("1.3.0", "~1.2.3", False),
        ("1.9.0", "~1", True),
        ("1.5.0", ">=1.0.0 <2.0.0", True),
        ("2.5.0", ">=1.0.0 <2.0.0 || >=2.4.0", True),
        ("1.2.3", "1.2.3", True),
        ("1.2.4", "=1.2.3", False),
        ("1.2.7", "1.2.x", True),
        ("3.0.0", "*", True),
        ("1.0.0", "<=1.0.0", True),
        ("1.0.1", ">1.0.0", True),
    ],
)
def test_semver_ranges(version: str, rng: str, ok: bool) -> None:
    from semver import satisfies

    assert satisfies(version, rng) is ok


# --- ISO 8601 -------------------------------------------------------------------


def test_iso8601() -> None:
    from iso8601 import parse_date, parse_datetime, parse_duration

    assert parse_date("2024-02-29") == date(2024, 2, 29)
    assert parse_datetime("2026-12-13T18:45:39+02:00") == datetime(
        2026, 12, 13, 18, 45, 39, tzinfo=timezone(timedelta(hours=2))
    )
    assert parse_datetime("2026-12-13 08:05Z") == datetime(2026, 12, 13, 8, 5, tzinfo=timezone.utc)
    assert parse_datetime("2026-12-13T08:05:01.5-0530").microsecond == 500000
    assert parse_datetime("2026-12-13T08:05").tzinfo is None
    assert parse_duration("P1W2DT3H4M5.5S") == timedelta(weeks=1, days=2, hours=3, minutes=4, seconds=5.5)
    assert parse_duration("PT0,5H") == timedelta(minutes=30)
    assert parse_duration("P3D") == timedelta(days=3)


@pytest.mark.parametrize(
    ("text", "column"),
    [("2023-02-29", 1), ("2023-13-01", 6), ("2023-01-01T24:00", 12), ("2023-01-01T10:61", 15)],
)
def test_iso8601_errors(text: str, column: int) -> None:
    from iso8601 import parse_datetime

    with pytest.raises(ParseError) as info:
        parse_datetime(text)
    assert info.value.column == column


@pytest.mark.parametrize("bad", ["P", "PT", "P1H", "1D"])
def test_iso8601_bad_durations(bad: str) -> None:
    from iso8601 import parse_duration

    with pytest.raises(ParseError):
        parse_duration(bad)


@given(st.datetimes(min_value=datetime(1000, 1, 1), max_value=datetime(9999, 12, 31)))
def test_iso8601_matches_fromisoformat(dt: datetime) -> None:
    from iso8601 import parse_datetime

    text = dt.isoformat()
    assert parse_datetime(text) == datetime.fromisoformat(text)


# --- IPv4 -----------------------------------------------------------------------


@given(st.integers(0, 2**32 - 1))
def test_ipv4_round_trip(n: int) -> None:
    from ipv4 import format_ip, parse_ip

    assert parse_ip(format_ip(n)) == n


def test_ipv4_networks() -> None:
    from ipv4 import parse_ip, parse_network

    net = parse_network("192.168.1.77/24")
    assert str(net) == "192.168.1.0/24"
    assert parse_ip("192.168.1.200") in net
    assert parse_ip("192.168.2.1") not in net
    assert str(parse_network("10.0.0.1")) == "10.0.0.1/32"
    assert parse_ip("0.0.0.0") in parse_network("1.2.3.4/0")


@pytest.mark.parametrize(
    ("bad", "column"), [("256.1.1.1", 1), ("1.2.3.04", 7), ("1.2.3", 6), ("1.2.3.4/33", 9)]
)
def test_ipv4_errors(bad: str, column: int) -> None:
    from ipv4 import parse_network

    with pytest.raises(ParseError) as info:
        parse_network(bad)
    assert info.value.column == column


# --- URLs -----------------------------------------------------------------------


def test_url() -> None:
    from url_parser import URL, parse_url

    assert parse_url("HTTPS://User:pw@Example.COM:8080/a%20b/c?x=1&y=two+words&flag#frag%21") == URL(
        "https",
        "User:pw",
        "example.com",
        8080,
        "/a b/c",
        [("x", "1"), ("y", "two words"), ("flag", "")],
        "frag!",
    )
    assert parse_url("http://[::1]/") == URL("http", None, "[::1]", None, "/")
    assert parse_url("ftp://host").path == "/"
    for bad in ["example.com", "http://host:99999/", "http:///x"]:
        with pytest.raises(ParseError):
            parse_url(bad)


# --- email ----------------------------------------------------------------------


def test_email() -> None:
    from email_address import Mailbox, parse_address, parse_address_list

    assert parse_address("first.last+tag@Sub.Example.ORG") == "first.last+tag@sub.example.org"
    assert parse_address('"john doe"@example.com') == '"john doe"@example.com'
    boxes = parse_address_list('Ada Lovelace <ada@example.com>, "Smith, J." <j@example.org>, bob@example.net')
    assert boxes == [
        Mailbox("Ada Lovelace", "ada@example.com"),
        Mailbox("Smith, J.", "j@example.org"),
        Mailbox(None, "bob@example.net"),
    ]
    assert str(boxes[0]) == "Ada Lovelace <ada@example.com>"
    assert parse_address_list("<x@y.io>") == [Mailbox(None, "x@y.io")]
    for bad in ["no-at-sign", "a@b", "a..b@c.com", "@c.com"]:
        with pytest.raises(ParseError):
            parse_address(bad)


# --- dice -----------------------------------------------------------------------


def test_dice() -> None:
    from dice import BinOp, Const, Dice, bounds, parse_dice, roll

    assert parse_dice("3d6+2") == BinOp("+", Dice(3, 6), Const(2))
    assert parse_dice("d%") == Dice(1, 100)
    assert parse_dice("2d20kh1") == Dice(2, 20, ("kh", 1))
    assert parse_dice("4d6d1") == Dice(4, 6, ("dl", 1))
    assert bounds(parse_dice("4d6dl1 + 2")) == (5, 20)
    assert bounds(parse_dice("-1d4 * 2 - 1d6")) == (-14, -3)
    assert bounds(parse_dice("2d20kl1")) == (1, 20)
    rng = random.Random(7)
    for formula in ["3d6+2", "2d20kh1", "4d6dl1", "1d8 * 2 - -1", "2d6dh1", "3d4kl2"]:
        lo, hi = bounds(parse_dice(formula))
        for _ in range(50):
            assert lo <= roll(parse_dice(formula), rng) <= hi
    with pytest.raises(ParseError):
        parse_dice("3d")


# --- cron -----------------------------------------------------------------------


def test_cron() -> None:
    from cron import next_run, parse_cron

    s = parse_cron("*/15 9-17 * * mon-fri")
    assert s.minutes == frozenset({0, 15, 30, 45})
    assert s.hours == frozenset(range(9, 18))
    assert s.weekdays == frozenset({1, 2, 3, 4, 5})
    assert next_run(s, datetime(2026, 12, 13, 18, 45)) == datetime(2026, 12, 14, 9, 0)  # Sunday -> Monday
    assert parse_cron("0 0 1,15 JAN,jul 7").weekdays == frozenset({0})
    assert parse_cron("0 0 1,15 JAN,jul *").months == frozenset({1, 7})
    assert parse_cron("5/20 * * * *").minutes == frozenset({5, 25, 45})
    assert parse_cron("@hourly") == parse_cron("0 * * * *")
    assert next_run(parse_cron("@yearly"), datetime(2026, 6, 1)) == datetime(2027, 1, 1)


@pytest.mark.parametrize(
    "bad", ["60 * * * *", "* * * *", "5-1 * * * *", "* * 0 * *", "*/0 * * * *", "@never"]
)
def test_cron_errors(bad: str) -> None:
    from cron import parse_cron

    with pytest.raises(ParseError):
        parse_cron(bad)


def test_cron_never() -> None:
    from cron import next_run, parse_cron

    with pytest.raises(ValueError, match="never"):
        next_run(parse_cron("0 0 31 2 *"), datetime(2026, 1, 1))


# --- chemistry --------------------------------------------------------------------


def test_chemistry() -> None:
    from chemistry import atoms, molar_mass

    assert atoms("H2O") == {"H": 2, "O": 1}
    assert atoms("Ca(OH)2") == {"Ca": 1, "O": 2, "H": 2}
    assert atoms("K4[Fe(CN)6]") == {"K": 4, "Fe": 1, "C": 6, "N": 6}
    assert atoms("CuSO4·5H2O") == {"Cu": 1, "S": 1, "O": 9, "H": 10}
    assert molar_mass("H2O") == pytest.approx(18.015)
    for bad in ["Xx2", "H2O)", "(H2O", "h2o", ""]:
        with pytest.raises(ParseError):
            atoms(bad)


# --- access log -------------------------------------------------------------------


LOG = (
    '127.0.0.1 - frank [10/Oct/2000:13:55:36 -0700] "GET /apache_pb.gif HTTP/1.0" 200 2326 '
    '"http://www.example.com/start.html" "Mozilla/4.08 [en] (Win98; I ;Nav)"'
)


def test_access_log() -> None:
    from access_log import parse_line, summarize

    e = parse_line(LOG)
    assert (e.host, e.ident, e.user, e.method, e.path, e.status, e.size) == (
        "127.0.0.1",
        None,
        "frank",
        "GET",
        "/apache_pb.gif",
        200,
        2326,
    )
    assert e.time == datetime(2000, 10, 10, 13, 55, 36, tzinfo=timezone(timedelta(hours=-7)))
    assert e.referer == "http://www.example.com/start.html"
    short = parse_line('::1 - - [01/Jan/2026:00:00:00 +0000] "POST /x HTTP/1.1" 404 -')
    assert (short.size, short.referer, short.agent) == (0, None, None)
    statuses, paths, bad = summarize([LOG, "", LOG.replace(" 200 ", " 500 "), "garbage"])
    assert statuses == {200: 1, 500: 1}
    assert paths["/apache_pb.gif"] == 2
    assert [n for n, _ in bad] == [4]


# --- HTTP -------------------------------------------------------------------------


def test_http_request() -> None:
    from http_request import parse_request

    req = parse_request(
        "POST /submit?x=1 HTTP/1.1\r\nHost: example.com\r\nAccept: a\r\nAccept: b\r\n"
        "X-Folded: one\r\n  two\r\nContent-Length: 5\r\n\r\nhello"
    )
    assert (req.method, req.target, req.version, req.body) == ("POST", "/submit?x=1", "1.1", "hello")
    assert req.header("ACCEPT") == "a, b"
    assert req.header("x-folded") == "one two"
    assert req.header("missing") is None
    with pytest.raises(ParseError):
        parse_request("GET / HTTP/1.1\r\nContent-Length: 10\r\n\r\nshort")
    with pytest.raises(ParseError):
        parse_request("GET /\r\n\r\n")


# --- shell words ------------------------------------------------------------------


def test_shell_words() -> None:
    from shell_words import split, split_pipeline

    assert split("""echo 'single $x' "double \\"q\\" \\$y" plain\\ space a"b c"'d'""") == [
        "echo",
        "single $x",
        'double "q" $y',
        "plain space",
        "ab cd",
    ]
    assert split("") == []
    assert split_pipeline("ls -l | grep x && echo ok; true") == [
        ["ls", "-l"],
        "|",
        ["grep", "x"],
        "&&",
        ["echo", "ok"],
        ";",
        ["true"],
    ]
    with pytest.raises(ParseError):
        split("echo 'open")


@given(st.lists(st.text(alphabet="ab $'\"\\ \t*", min_size=1, max_size=6), max_size=5))
def test_shell_words_matches_shlex(args: list[str]) -> None:
    from shell_words import split

    line = " ".join(shlex.quote(a) for a in args)
    assert split(line) == shlex.split(line) == args


# --- glob -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("glob", "path", "ok"),
    [
        ("*.py", "a.py", True),
        ("*.py", "dir/a.py", False),
        ("src/**/*.py", "src/a.py", True),
        ("src/**/*.py", "src/a/b/c.py", True),
        ("**", "a/b/c", True),
        ("file?.txt", "file1.txt", True),
        ("file?.txt", "file10.txt", False),
        ("[a-c]x", "bx", True),
        ("[!a-c]x", "bx", False),
        ("*.{py,pyi}", "m.pyi", True),
        ("{a,b{c,d}}", "bd", True),
        ("{a,b{c,d}}", "b", False),
        ("a\\*b", "a*b", True),
        ("a\\*b", "axb", False),
        ("x,y}", "x,y}", True),
        ("[]]", "]", False),
    ],
)
def test_glob(glob: str, path: str, ok: bool) -> None:
    from glob_pattern import matches

    if glob == "[]]":
        with pytest.raises(ParseError):
            matches(glob, path)
        return
    assert matches(glob, path) is ok


# --- search queries ---------------------------------------------------------------


ISSUES = [
    {"title": "Crash on start", "status": "open", "label": ["bug"], "size": 12},
    {"title": "Add dark mode", "status": "open", "label": ["feature"], "size": 3},
    {"title": "Typo in docs", "status": "closed", "label": ["bug", "docs"], "size": 1},
]


@pytest.mark.parametrize(
    ("query", "titles"),
    [
        ("label:bug", ["Crash on start", "Typo in docs"]),
        ("label:bug -status:closed", ["Crash on start"]),
        ("label:bug AND NOT status:closed", ["Crash on start"]),
        ("dark OR typo", ["Add dark mode", "Typo in docs"]),
        ('"on start"', ["Crash on start"]),
        ("size:>=3 size:<12", ["Add dark mode"]),
        ("size:>100 OR (status:closed label:docs)", ["Typo in docs"]),
        ("nothing", []),
    ],
)
def test_search_query(query: str, titles: list[str]) -> None:
    from search_query import compile_query, parse_query

    q = compile_query(parse_query(query))
    assert [i["title"] for i in ISSUES if q(i)] == titles


def test_search_query_tree_and_errors() -> None:
    from search_query import And, Not, Or, Text, parse_query

    assert parse_query("a b OR -c") == Or(And(Text("a"), Text("b")), Not(Text("c")))
    for bad in ["(a", "a AND", "OR"]:
        with pytest.raises(ParseError):
            parse_query(bad)


# --- lisp -------------------------------------------------------------------------


def test_lisp() -> None:
    from lisp import Symbol, read, run

    assert read('(a -1 2.5 "s" #t \'q) ; c') == [
        [Symbol("a"), -1, 2.5, "s", True, [Symbol("quote"), Symbol("q")]]
    ]
    assert run("(define (fact n) (if (< n 2) 1 (* n (fact (- n 1))))) (fact 20)") == 2432902008176640000
    assert run("(define (make-adder n) (lambda (x) (+ x n))) ((make-adder 3) 4)") == 7
    assert run("(let ((x 2) (y 3)) (* x y))") == 6
    assert run("(cons 1 (cdr (list 9 2 3)))") == [1, 2, 3]
    assert run("(car '(a b))") == "a"
    assert run("(if #f 1)") is False
    assert run("(null? '())") is True
    assert run("(- 5)") == -5
    assert run("(/ 8 2 2)") == 2.0
    assert run("(define (loop n) (if (= n 0) 'done (loop (- n 1)))) (loop 5000)") == "done"
    assert run("()") == []
    with pytest.raises(NameError):
        run("(undefined 1)")
    with pytest.raises(TypeError):
        run("((lambda (x) x))")
    with pytest.raises(ParseError):
        read("(1 2")


# --- template engine --------------------------------------------------------------


def test_template_engine() -> None:
    from template_engine import Template

    t = Template(
        "{# c #}Hi {{ user.name | title }}!"
        "{% if not user.admin %} guest{% endif %}"
        "{% for x in items %}[{{ loop.index }}:{{ x | upper }}{% if loop.last %}.{% endif %}]{% endfor %}"
        "{% if n > 2 %}big{% elif n == 2 %}two{% else %}small{% endif %}"
    )
    assert t.render(user={"name": "ada lovelace", "admin": False}, items=["a", "b"], n=2) == (
        "Hi Ada Lovelace! guest[1:A][2:B.]two"
    )
    assert t.render(user={"name": "x", "admin": True}, items=[], n=5) == "Hi X!big"
    assert (
        Template("{{ s | trim | length }} {{ h | escape }} {{ missing }}").render(s=" ab ", h="<b>")
        == "2 &lt;b&gt; "
    )
    assert Template('{% if a != "x" %}y{% endif %}{% if b <= 1 %}z{% endif %}').render(a="q", b=1) == "yz"

    class Obj:
        attr = "value"

    assert Template("{{ o.attr }}").render(o=Obj()) == "value"
    for bad in ["{{ x | shout }}", "{% if x %}open", "{% for x in xs %}{{ x }", "{% endif %}"]:
        with pytest.raises(ParseError):
            Template(bad)


# --- markdown ---------------------------------------------------------------------


def test_markdown() -> None:
    from markdown_lite import render_inline, to_html

    assert render_inline("a **b** *c* `d<` [e](http://x?a=1&b=2) \\*f\\* 2 * 3 <g>") == (
        'a <strong>b</strong> <em>c</em> <code>d&lt;</code> <a href="http://x?a=1&amp;b=2">e</a> '
        "*f* 2 * 3 &lt;g&gt;"
    )
    assert render_inline("__u__ _v_ [unclosed") == "<strong>u</strong> <em>v</em> [unclosed"
    md = "## Title ##\n\npara one\ncontinues\n\n* x\n+ y\n\n1) one\n\n> q\n\n***\n```\ncode <\n```\n"
    assert to_html(md) == (
        "<h2>Title</h2>\n<p>para one continues</p>\n<ul>\n<li>x</li>\n<li>y</li>\n</ul>\n"
        "<ol>\n<li>one</li>\n</ol>\n<blockquote>\n<p>q</p>\n</blockquote>\n<hr>\n"
        "<pre><code>code &lt;\n</code></pre>"
    )
    assert to_html("") == ""


# --- XML --------------------------------------------------------------------------


def test_xml() -> None:
    from xml_lite import Element, parse_xml

    doc = parse_xml(
        '<?xml version="1.0"?>\n<!-- top -->\n<root a="1" b="x &amp; y">'
        "text &lt;&#65;&#x42;&gt;<child/><child n='no'/>"
        '<child n="2">two</child><![CDATA[<raw>]]><!-- c --></root>\n'
    )
    assert doc.tag == "root"
    assert doc.attrs == {"a": "1", "b": "x & y"}
    assert doc.children[0] == "text <AB>"
    assert [c.attrs.get("n") for c in doc.find_all("child")] == [None, "no", "2"]
    assert doc.text() == "text <AB>two<raw>"
    assert parse_xml("<a><b/></a>") == Element("a", {}, [Element("b")])


@pytest.mark.parametrize(("bad", "column"), [("<a><b></a>", 7), ("<a>", 4), ("<a x=1/>", 6), ("text", 1)])
def test_xml_errors(bad: str, column: int) -> None:
    from xml_lite import parse_xml

    with pytest.raises(ParseError) as info:
        parse_xml(bad)
    assert info.value.column == column


# --- TOML -------------------------------------------------------------------------

TOML_DOC = """
# a comment
title = "TOML \\"example\\" \\u00e9"
literal = 'C:\\path'
[owner]
name = "Tom"
dob = 1979-05-27T07:32:00-08:00
born = 1979-05-27
"quoted key" = true
[database]
ports = [ 8000, 8001, 8002, ]
data = [ ["delta", "phi"], [3.14] ]
temp = { cpu = 79.5, case = 72.0 }
enabled = false
hex = 0xDEAD_beef
oct = 0o755
bin = 0b1101
big = 1_000_000
sci = 6.626e-34
neg = -inf
site."google.com" = true
[[products]]
name = "Hammer"
[[products]]
name = "Nail"
[servers.alpha]
ip = "10.0.0.1"
multi = \"\"\"
Roses are red
  Violets are \\
  blue\"\"\"
raw = '''
  no \\escapes'''
"""


def test_toml_matches_tomllib() -> None:
    from toml_lite import loads

    tomllib = pytest.importorskip("tomllib")  # new in Python 3.11

    assert loads(TOML_DOC) == tomllib.loads(TOML_DOC)
    pyproject = (EXAMPLES.parent / "pyproject.toml").read_text()
    assert loads(pyproject) == tomllib.loads(pyproject)
    assert loads("") == {}


def test_toml_errors() -> None:
    from toml_lite import loads

    with pytest.raises(ValueError, match="defined twice"):
        loads("a = 1\na = 2\n")
    for bad in ["a = \n", "a = [1, 2\n", "= 1\n", 'a = "x\n']:
        with pytest.raises(ParseError):
            loads(bad)


# --- tiny language ----------------------------------------------------------------


def test_tiny_lang() -> None:
    from tiny_lang import DEMO, TinyError, run

    assert run(DEMO) == [
        "1",
        "1",
        "Fizz",
        "3",
        "Buzz",
        "Fizz",
        "13",
        "21",
        "Fizz",
        "Buzz",
        "89",
        "Fizz",
        "233",
        "377",
        "FizzBuzz",
    ]
    assert run(
        '/* block */ let s = "a"; print(s + "b"); print(not (1 > 2) and true); print(false or 7 % 4 == 3);'
    ) == [
        "ab",
        "true",
        "true",
    ]
    assert run("fn f() { print(1); } f(); let x = f(); print(x == x); print(-2 * 3 / 4);") == [
        "1",
        "1",
        "true",
        "-1.5",
    ]
    for src, msg in [
        ("print(y);", "1:7: undefined variable 'y'"),
        ("x = 1;", "1:1: assignment to undeclared variable 'x'"),
        ("g();", "1:1: undefined function 'g'"),
        ("fn f(a) { return a; }\nf(1, 2);", "2:1: f() takes 1 arguments, got 2"),
    ]:
        with pytest.raises(TinyError, match=re.escape(msg)):
            run(src)
    for bad in ["let = 1;", "let let = 1;", "if 1 { print(1); ", "print(1 < 2 < 3);", "let x = 1"]:
        with pytest.raises(ParseError):
            run(bad)


# --- brainfuck --------------------------------------------------------------------


def test_brainfuck() -> None:
    from brainfuck import HELLO, Add, Loop, Move, program, run

    assert run(HELLO) == "Hello World!\n"
    assert run(",[.,]", stdin="echo") == "echo"
    assert run("comment +++ more -- [ > + < - ] text") == ""
    assert program.parse_all("+++>>[-]") == (Add(3), Move(2), Loop((Add(-1),)))
    with pytest.raises(ParseError):
        run("[[]")
    with pytest.raises(ParseError):
        run("]")
    with pytest.raises(RuntimeError, match="step limit"):
        run("+[]", max_steps=1000)


# --- SQL --------------------------------------------------------------------------

USERS = [
    {"id": 1, "name": "Ada", "age": 36, "team": "a"},
    {"id": 2, "name": "Linus", "age": 17, "team": "b"},
    {"id": 3, "name": "Grace", "age": 85, "team": "a"},
    {"id": 4, "name": "Anon", "age": None, "team": None},
]
TEAMS = [{"code": "a", "title": "Alpha"}, {"code": "b", "title": "Beta"}]
DB: dict[str, list[dict[str, Any]]] = {"users": USERS, "teams": TEAMS}


@pytest.mark.parametrize(
    ("sql", "rows"),
    [
        ("select name from users where age >= 18 order by name", [{"name": "Ada"}, {"name": "Grace"}]),
        (
            "SELECT team, COUNT(*) AS n, AVG(age) avg_age FROM users "
            "WHERE team IS NOT NULL GROUP BY team ORDER BY n DESC",
            [{"team": "a", "n": 2, "avg_age": 60.5}, {"team": "b", "n": 1, "avg_age": 17.0}],
        ),
        (
            "select u.name, t.title from users u join teams t on u.team = t.code "
            "where u.name like 'G%' or u.age between 10 and 20",
            [{"name": "Linus", "title": "Beta"}, {"name": "Grace", "title": "Alpha"}],
        ),
        (
            "select u.name, t.title from users as u left join teams t on u.team = t.code where u.id = 4",
            [{"name": "Anon", "title": None}],
        ),
        ("select * from users where name not in ('Ada', 'Anon') and age is not null limit 1;", [USERS[1]]),
        ("select distinct team from users where team is not null", [{"team": "a"}, {"team": "b"}]),
        (
            "select max(age), min(age), sum(age), count(age) from users",
            [{"max(age)": 85, "min(age)": 17, "sum(age)": 138, "count(age)": 3}],
        ),
        (
            "select name, age * 2 + 1 as x from users "
            "where not age < 30 and name not like '%x%' order by age desc",
            [{"name": "Grace", "x": 171}, {"name": "Ada", "x": 73}],
        ),
        (
            "select name from users where age is null or name in ('Ada') -- comment",
            [{"name": "Ada"}, {"name": "Anon"}],
        ),
        ("select name from users where age > 100", []),
        ("select avg(age) from users where age > 100", [{"avg(age)": None}]),
        ("select -id, 'it''s' as s from users where id = 1 and true", [{"?column?": -1, "s": "it's"}]),
    ],
)
def test_sql(sql: str, rows: list[dict[str, object]]) -> None:
    from sql_select import execute

    assert execute(sql, DB) == rows


def test_sql_ast_and_errors() -> None:
    from sql_select import Col, Lit, Op, parse_select

    q = parse_select('SELECT "weird name" FROM t WHERE a <> 1 ORDER BY a, b ASC LIMIT 5')
    assert q.items[0].expr == Col(None, "weird name")
    assert q.where == Op("!=", (Col(None, "a"), Lit(1)))
    assert q.order_by == ((Col(None, "a"), False), (Col(None, "b"), False))
    assert q.limit == 5
    for bad in [
        "select from users",
        "select a",
        "select a from",
        "select a from t where",
        "select a from t limit x",
    ]:
        with pytest.raises(ParseError):
            parse_select(bad)


# --- regex engine -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("pattern", "text"),
    [
        ("(a|b)*abb", "aababb"),
        ("a{2,3}", "aaa"),
        ("a{2,3}", "aaaa"),
        ("a{2,}", "aaaaa"),
        ("a{2}", "aa"),
        ("[a-c]+\\d?", "abc5"),
        ('[^"]*', 'ab"c'),
        ("a.c", "a\nc"),
        ("\\w+@\\w+\\.com", "me@x.com"),
        ("\\D\\W\\S", "a b"),
        ("(?:ab)+", "abab"),
        ("^ab$", "ab"),
        ("x?y+z*", "yyy"),
        ("[\\d_-]+", "1_-2"),
        ("a\\tb", "a\tb"),
        ("", ""),
    ],
)
def test_regex_engine(pattern: str, text: str) -> None:
    from regex_engine import compile_regex

    assert compile_regex(pattern).fullmatch(text) == bool(re.fullmatch(pattern, text))


def test_regex_engine_is_linear() -> None:
    from regex_engine import compile_regex

    # (a*)*b on a run of a's takes exponential time in backtracking engines.
    assert compile_regex("(a*)*b").fullmatch("a" * 2000) is False
    assert compile_regex("b+").search("aabbc") is True
    assert compile_regex("z").search("aabbc") is False


@pytest.mark.parametrize("bad", ["(ab", "a{3,1}", "[z-a]", "*a", "a)", "[abc"])
def test_regex_engine_errors(bad: str) -> None:
    from regex_engine import parse_regex

    with pytest.raises(ParseError):
        parse_regex(bad)


_regex_atoms = st.sampled_from(["a", "b", ".", "[ab]", "[^a]", "\\d", "(a|b)", "(ab)", "c"])
_regex_quant = st.sampled_from(["", "*", "+", "?", "{1,2}", "{2}"])
_regexes = st.lists(st.tuples(_regex_atoms, _regex_quant).map("".join), min_size=1, max_size=4).map("".join)


@given(_regexes, st.text(alphabet="abc1", max_size=8))
def test_regex_engine_matches_re(pattern: str, text: str) -> None:
    from regex_engine import compile_regex

    assert compile_regex(pattern).fullmatch(text) == bool(re.fullmatch(pattern, text))
    assert compile_regex(pattern).search(text) == bool(re.search(pattern, text))


# --- indentation ------------------------------------------------------------------


def test_indentation() -> None:
    from indentation import load

    text = (
        "# config\nserver:\n  host: example.com\n  ports:\n    - 80\n    - 443\n\n"
        "  tags:\n    - name: a\n      x: 1.5\n    - name: b\n"
        'debug: false\nempty:\nmsg: "hi there"  # note\nnothing: ~\n'
    )
    assert load(text) == {
        "server": {
            "host": "example.com",
            "ports": [80, 443],
            "tags": [{"name": "a", "x": 1.5}, {"name": "b"}],
        },
        "debug": False,
        "empty": None,
        "msg": "hi there",
        "nothing": None,
    }
    assert load("- a\n- b") == ["a", "b"]
    assert load("") is None


@pytest.mark.parametrize(
    ("bad", "line"), [("a:\n  b: 1\n   c: 2\n", 3), ("a: 1\n  b: 2\n", 2), ("- a\nb: 1\n", 2)]
)
def test_indentation_errors(bad: str, line: int) -> None:
    from indentation import load

    with pytest.raises(ParseError) as info:
        load(bad)
    assert info.value.line == line


# --- error messages tutorial ------------------------------------------------------


def test_error_messages_example() -> None:
    from error_messages import check_file, int_range, labelled, noisy, port, quiet, raw, summary

    assert summary(raw, "x = ?") == "1:5: unexpected '?', expecting /[0-9]+/"
    assert summary(labelled, "x = ?") == "1:5: unexpected '?', expecting number"
    assert summary(noisy, "( x") == "1:3: unexpected 'x', expecting ' ' or ')'"
    assert summary(quiet, "( x") == "1:3: unexpected 'x', expecting ')'"
    assert summary(port, "80") == "80"
    assert summary(port, "99999") == "1:1: unexpected '99999', expecting port 1-65535"
    assert summary(int_range, "9-3") == "1:4: range 9-3 runs backwards"
    values, problems = check_file("a = 1\nb = two\n# c\n\nd 4\n")
    assert values == {"a": 1}
    assert [(p.line, p.column) for p in problems] == [(2, 5), (5, 3)]
