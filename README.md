# pyparsec

[![CI](https://github.com/xmonader/pyparsec/actions/workflows/ci.yml/badge.svg)](https://github.com/xmonader/pyparsec/actions/workflows/ci.yml)

Typed parser combinators for Python, in the style of Haskell's
[Parsec](https://hackage.haskell.org/package/parsec). Build parsers from small
pieces, get back plain Python values, and get error messages that say where the
input went wrong and what was expected there.

```python
from pyparsec import char, letters, many, whitespace

greeting = letters >> char(",") >> many(whitespace) >> letters

greeting.parse("Hello, World!")
# Right(['Hello', ',', ' ', 'World'], remaining='!')

greeting.parse_all("Hello, 42")
# pyparsec.errors.ParseError: 1:8: unexpected '4', expecting letter or whitespace
#   |
# 1 | Hello, 42
#   |        ^
```

- **Typed.** `Parser[T]` carries the type of its value. The package passes
  `mypy --strict` and pyright strict and ships `py.typed`.
- **Good errors.** Line, column, the offending line with a caret, and every
  alternative that was expected at the failure point.
- **No dependencies.** Pure Python, 3.10 to 3.14.
- **No copying.** Parsers work on offsets into the input, so parsing does not
  re-slice the string.

## Install

The name `pyparsec` on PyPI belongs to a different project, so install from
GitHub:

```sh
pip install "git+https://github.com/xmonader/pyparsec"
```

## Running a parser

```python
from pyparsec import ParseError, Right, char

a = char("a")

a.parse("abc")  # Right('a', remaining='bc'); a("abc") is the same
a.parse("xyz")  # Left("1:1: unexpected 'x', expecting 'a'")
a.parse_all("a")  # 'a'; raises ParseError if it fails or input is left over

res = a.parse("abc")
if isinstance(res, Right):  # or simply: if res:
    value, rest = res.unwrap()  # ('a', 'bc'); also res.value and res.remaining
else:
    print(res.error)  # a ParseError

try:
    a.parse_all("ab")
except ParseError as err:
    err.line, err.column  # (1, 2)
    err.expected  # ('end of input',)
    err.unexpected  # "'b'"
    err.summary  # "1:2: unexpected 'b', expecting end of input"
```

`parse` matches a prefix and returns `Right` or `Left`. `parse_all` requires the
whole input to match and either returns the value or raises.

## Two ways to combine parsers

### Token lists with `>>`

`a >> b` runs `a` then `b` and collects their values into one flat list. This is
the quickest way to write a small grammar and is pyparsec's original style.

```python
from pyparsec import char, letters, many, optionally, whitespace

sentence = letters >> char(",").suppress() >> many(whitespace).suppress() >> letters >> optionally(char("!"))
sentence.parse_all("Hello, World!")  # ['Hello', 'World', '!']
```

- List values are spliced into the token list. Call `.group()` on a parser to
  keep its list as one nested token.
- `.suppress()` leaves a parser's value out of the list. It returns a new parser
  and does not change the original.
- `a << b` runs both and keeps only `a`'s value.

### Typed values with `then`, `skip`, `seq` and `@generate`

For structured results, the typed combinators keep each value's type:

```python
from pyparsec import digits, letters, seq, symbol

pair = seq(letters.skip(symbol("=")), digits.map(int))  # Parser[tuple[str, int]]
pair.parse_all("width=80")  # ('width', 80)

block = symbol("{").then(letters).skip(symbol("}"))  # Parser[str]
```

`@generate` gives a do-notation style for longer rules. Each `yield` runs a
parser and evaluates to its value:

```python
from pyparsec import char, generate, letters, num_as_int


@generate
def assignment():
    name = yield letters
    yield char("=")
    value = yield num_as_int
    return (name, value)


assignment.parse_all("x=42")  # ('x', 42)
```

## Choice, backtracking and error messages

`a | b` tries `a`, and if it fails tries `b` from the same position, however much
of the input `a` had read. There is no `try`/`attempt` to remember.

When everything fails, the error is the one that got furthest into the input,
and the expectations of all failures at that point are merged:

```python
from pyparsec import char, digit, many

(many(digit) >> char(";")).parse_all("12x")
# ParseError: 1:3: unexpected 'x', expecting ';' or digit
```

Use `.label("name")` to replace low-level expectations with a name, and
`.hidden()` to leave a parser, such as whitespace, out of the list altogether
(`spaces`, `lexeme` and `symbol` are already hidden):

```python
from pyparsec import regex

identifier = regex(r"[a-z_][a-z0-9_]*").label("identifier")
```

## Recursive grammars

Use `Forward` for a rule that refers to itself:

```python
from pyparsec import Forward, enclosed, num_as_int, sep_by, symbol

value = Forward()
array = enclosed(symbol("["), sep_by(symbol(","), value), symbol("]"))
value.define(num_as_int | array)

value.parse_all("[1,[2,3],[]]")  # [1, [2, 3], []]
```

`forward(lambda: ...)` does the same with a function that returns the parser on
first use.

Each level of nesting uses several Python stack frames, so the nesting depth of
recursive grammars is limited by `sys.getrecursionlimit()`: about 100 levels for
the JSON example with the default limit of 1000. Raise the limit if you need to
parse deeper input. Repetition (`many`, `sep_by`, ...) is iterative and has no
such limit.

## Lexers and operator precedence

`Lexer` bundles the usual tokens of a programming language: each one skips the
whitespace and comments after it. `expression` builds an operator-precedence
parser from a table of levels, listed from the tightest to the loosest:

```python
import operator

from pyparsec import Forward, InfixL, InfixR, Lexer, Prefix, expression

lex = Lexer(line_comment="#")
expr = Forward()
expr.define(
    expression(
        lex.number | lex.parens(expr),
        [
            [InfixR(lex.symbol("^").result(operator.pow))],
            [Prefix(lex.symbol("-").result(operator.neg))],
            [InfixL(lex.symbol("*").result(operator.mul)), InfixL(lex.symbol("/").result(operator.truediv))],
            [InfixL(lex.symbol("+").result(operator.add)), InfixL(lex.symbol("-").result(operator.sub))],
        ],
    )
)
calculator = lex.space.then(expr)

calculator.parse_all("2 ^ 3 ^ 2 - (1 + 2) * -4  # comment")  # 524
```

`InfixN` makes a non-associative operator, so `a < b < c` is an error, and
`Postfix` handles operators such as `!`. The [tiny language](examples/tiny_lang.py)
and [SQL](examples/sql_select.py) examples use both tools for a whole language.

## Reference

### Running

| Call | Result |
| --- | --- |
| `p.parse(text)`, `p(text)`, `run_parser(p, text)` | `Right(value, remaining)` or `Left(error)` |
| `p.parse_all(text)` | the value, or raises `ParseError`; the input must be fully consumed |

### Characters and strings

| Parser | Matches |
| --- | --- |
| `char(c)` | the character `c` |
| `chars(s, ignore_case=False)`, `parse_string(s)` | the string `s`, as a whole |
| `any_of(cs)`, `none_of(cs)` | one character in, or not in, `cs` |
| `satisfy(pred, expected)` | one character for which `pred` is true |
| `any_char` | any one character |
| `regex(pattern, flags=0, group=0)` | a regular expression at the current position |
| `letter`, `lletter`, `uletter`, `digit`, `whitespace` | one ASCII letter, lowercase letter, uppercase letter, digit or whitespace character |
| `letters`, `word`, `digits`, `alphanumword` | runs of those, as strings |
| `num_as_int`, `integer`, `number` | digits as `int`; a signed `int`; a JSON number as `int` or `float` |
| `quotedword` | a word in matching `"` or `'` quotes |
| `quoted_string(quote='"')`, `string_literal` | a quoted string with escapes (`\n`, `\t`, `\"`, `\xHH`, `\uHHHH`, ...), decoded |
| `identifier`, `keyword(word)` | a Unicode identifier; `word` not followed by a letter, digit or `_`, then whitespace |
| `skip_space(line_comment, block_comment)` | whitespace and comments, skipped |
| `eof` | the end of input |
| `position` | the current offset, consuming nothing |

### Combinators

| Combinator | Result |
| --- | --- |
| `a >> b`, `and_then(a, b)` | a flat token list of both values |
| `a << b`, `a.skip(b)` | `a`'s value |
| `a.then(b)` | `b`'s value |
| `seq(a, b, ...)` | a tuple of the values |
| `a \| b`, `or_else(a, b)`, `choice([a, b, ...])` | the first that succeeds |
| `many(p)`, `many1(p)` | a list of zero or more, or one or more, values |
| `count(p, k)`, `n(p, k)`, `p * k` | a list of exactly `k` values |
| `repeat(p, min, max=None)` | a list of `min` to `max` values |
| `sep_by(sep, p)`, `sep_by1(sep, p)` | a list of `p` values; separators are dropped |
| `sep_end_by(sep, p)`, `sep_end_by1(sep, p)` | the same, with an optional trailing separator |
| `end_by(sep, p)`, `end_by1(sep, p)` | a list of `p` values, each followed by `sep` |
| `many_till(p, end)` | a list of `p` values up to `end`, which is consumed |
| `skip_many(p)` | `None` |
| `optionally(p, default=Nothing())`, `option`, `p.optional()` | the value, or `default` |
| `between(o, p, c)`, `surrounded_by(s, p)` | a token list of all three values |
| `enclosed(o, p, c)` | `p`'s value |
| `chainl1(p, op)`, `chainr1(p, op)` | `p` values combined left or right with the functions `op` returns |
| `expression(term, table)` | an operator-precedence parser; the table holds `Prefix`, `Postfix`, `InfixL`, `InfixR` and `InfixN` levels |
| `lookahead(p)`, `not_followed_by(p)` | a check that consumes nothing |
| `until(p)`, `until_seq(s)` | a suppressed lookahead, for `a << until(b)` |
| `lexeme(p)`, `symbol(s)`, `spaces` | `p` or `s` followed by skipped whitespace |
| `pure(x)`, `fail(msg)` | always succeed with `x`, or always fail |
| `Forward()`, `forward(f)` | recursive rules |
| `generate` | the do-notation decorator |
| `Lexer(line_comment, block_comment)` | `space`, `lexeme`, `symbol`, `keyword`, `identifier(reserved)`, `integer`, `number`, `string`, `parens`, `brackets`, `braces`, `comma_sep`, `semi_sep` |

### Parser methods

`map(f)`, `starmap(f)` (call `f` with the items of a tuple), `bind(f)`,
`result(x)`, `then(p)`, `skip(p)`, `between(open, close)` (keeps the middle),
`filter(pred, expected)` (fail unless `pred(value)`), `spanned()` (a `Spanned`
with `value`, `start` and `end`), `recognize()` (the matched text), `label(name)`,
`hidden()`, `suppress()`, `group()`, `join(sep="")`, `many()`, `many1()`,
`repeat(min, max)`, `optional(default=None)`, `sep_by(sep)`, `sep_by1(sep)`,
`sep_end_by(sep)` and `end_by(sep)`. Use `Parser.from_function(fn, expected)` to
write a primitive by hand.

The method `p.optional()` gives `None` when `p` does not match; the function
`optionally(p)` keeps its 0.x default of `Nothing()`.

### Errors

- `ParseError` has `line` and `column` (1-based, counted in characters), `pos`
  (the offset), `expected`, `unexpected`, `messages`, `summary` and
  `source_line`. `str(error)` gives the report with a caret.
- `GrammarError` is raised for a grammar that cannot work, such as `many(p)`
  where `p` can succeed without consuming input, which would loop forever.

## Examples

The [`examples`](examples) folder has more than thirty complete, tested programs;
[its README](examples/README.md) lists them all. Start with
[`tour.py`](examples/tour.py), which walks through the API one parser at a time.
A few others:

- Data formats: [JSON](examples/json_parser.py), [CSV](examples/csv_parser.py),
  [TOML](examples/toml_lite.py), [XML](examples/xml_lite.py), an
  [indentation-based outline](examples/indentation.py) and
  [Markdown to HTML](examples/markdown_lite.py). JSON, CSV and TOML are checked
  against the standard library.
- Everyday values: [semantic versions and ranges](examples/semver.py),
  [ISO 8601](examples/iso8601.py), [cron](examples/cron.py),
  [URLs](examples/url_parser.py), [email addresses](examples/email_address.py)
  and [IPv4 networks](examples/ipv4.py).
- Languages: a [Lisp](examples/lisp.py), a [small imperative language](examples/tiny_lang.py),
  a [template engine](examples/template_engine.py), a
  [SQL `SELECT` engine](examples/sql_select.py) and a
  [regular-expression engine](examples/regex_engine.py) that never backtracks.
- [Error messages](examples/error_messages.py): how to make errors read well, and
  how to report every bad line in a file.

## Performance

The [JSON benchmark](benchmarks/bench_json.py) parses about 1 MiB/s on CPython
3.13 on a small cloud VM. Character-by-character combinators are the slow path.
`regex` is much faster for tokens such as numbers, identifiers and strings, and
the examples use it that way.

## Upgrading from 0.x

1.0 keeps most of the 0.x API, but `many`, `many1` and `p * n` now return lists,
`map` passes the value itself instead of a one-item list, and `<<` keeps only its
left value. The [changelog](CHANGELOG.md) lists every change and what to do.

## Development

```sh
pip install -e . --group dev    # needs pip 25.1 or newer
pytest --cov                    # tests, including Hypothesis property tests
mypy                            # strict; also checks the tests and examples
pyright
ruff check . && ruff format --check .
python benchmarks/bench_json.py
```

CI runs these on every push and pull request, with tests on Python 3.10 to 3.14
on Linux and on Python 3.13 on macOS and Windows.

## License

BSD 3-Clause. See [LICENSE](LICENSE).
