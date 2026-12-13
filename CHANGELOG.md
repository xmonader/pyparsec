# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## 1.0.0 - 2026-12-13

A rewrite of the engine for correctness, speed, typing and error messages. Most
0.x code keeps working; the breaking changes are listed below with what to do.

### Added

- Full type hints (`Parser[T]`), checked with `mypy --strict` and `pyright` strict;
  the package ships `py.typed`.
- Errors with line, column, what was expected and what was found, plus the source
  line with a caret: `ParseError.summary`, `str(error)`, `line`, `column`,
  `expected`, `unexpected`.
- `Parser.parse_all(text)`: parse the whole input, return the value, raise
  `ParseError`.
- Typed sequencing: `then`, `skip`, `seq(...)`, `bind`, `result`, and `@generate`
  for do-notation style parsers.
- Combinators: `satisfy`, `none_of`, `any_char`, `regex`, `eof`, `position`,
  `lookahead`, `not_followed_by`, `many_till`, `skip_many`, `count`, `chainl1`,
  `chainr1`, `enclosed`, `lexeme`, `symbol`, `spaces`, `integer`, `number`,
  `Forward`, `fail`, `pure`, `Parser.from_function`.
- `Parser.label(name)` and `Parser.hidden()` to control `expecting ...` lists.
- `Parser.group()` keeps a list as one token inside a `>>` chain;
  `Parser.join()` turns a list of strings into a string.
- `GrammarError` for grammars that would loop forever, such as `many(optionally(p))`.
- Packaging (`pyproject.toml`), tests with Hypothesis property tests, GitHub
  Actions CI, examples (JSON, calculator, UUID, INI) and a benchmark.
- `expression(term, table)` with `Prefix`, `Postfix`, `InfixL`, `InfixR` and
  `InfixN` operators, for operator-precedence grammars.
- `Lexer`, which bundles whitespace and comment skipping with `symbol`, `keyword`,
  `identifier(reserved)`, `integer`, `number`, `string`, `parens`, `brackets`,
  `braces`, `comma_sep` and `semi_sep`.
- Text parsers: `identifier`, `keyword(word)`, `quoted_string(quote)` and
  `string_literal` (escapes decoded), `skip_space(line_comment, block_comment)`,
  and `chars(s, ignore_case=True)`.
- Repetition: `repeat(p, min, max)`, `sep_end_by`, `sep_end_by1`, `end_by` and
  `end_by1`, also as methods.
- Parser methods: `starmap(f)`, `filter(pred, expected)`, `spanned()` (returns a
  `Spanned` with `value`, `start` and `end`), `recognize()` and
  `between(open, close)`, which keeps the middle value like `enclosed`.
- `Parser.optional()` defaults to `None`. The `optionally(p)` function keeps the
  0.x default of `Nothing()`.
- Twenty-eight more examples, each tested, from CSV, TOML and XML to cron, semantic
  versions, a Lisp, a template engine, a SQL `SELECT` engine and a
  regular-expression engine. See `examples/README.md`.

### Fixed

- `optionally(p)` and `sep_by(...)` no longer throw away the rest of the input when
  they match nothing.
- `many` no longer recurses (it failed with `RecursionError` near 1000 items) and no
  longer combines values with `+` (so `many(num_as_int)` returned a sum).
- `suppress()` returns a new parser instead of changing the one it is called on.
  In 0.x, `ws = whitespace.suppress()` silently suppressed `whitespace` everywhere.
- `forward(...)` returns a real `Parser`, so `|`, `>>` and methods work on it.
- `sep_by` drops separators and returns the list of items.
- `quotedword` requires matching quotes and returns the word.
- `alphanumword` parses a letter followed by letters and digits.
- `ap` is a proper applicative apply on parsers.
- Parsing is linear: the input is no longer re-sliced at every character.
- `p | q` failing reports both expectations instead of `"Failed at both"`.

### Changed (breaking)

| 0.x | 1.0 | What to do |
| --- | --- | --- |
| `many`, `many1`, `n`/`p * k` concatenated strings (`"aaa"`) | They return lists (`["a", "a", "a"]`) | Add `.join()` for a string: `many(letter).join()`. `digits`, `letters` and `word` still return strings. |
| `p.map(f)` passed `f` a list (`[value]`) | `f` gets the value itself | `"".join(x)` still works on strings; replace `x[0]` with `x`. |
| `a << b` was the same as `a >> b` | `a << b` keeps only `a`'s value (Parsec's `<*`) | Use `>>` where you want both values. |
| `Right((value, rest))`, `res.val[0]` | `Right(value, remaining)`, `res.value`, `res.remaining` | `res.val` and `res.unwrap()` still return `(value, rest)`. |
| `Left.errmsg` was free text | `Left.error` is a `ParseError`; `errmsg` is its one-line summary | Read `res.error` for details. |
| `Parser(f)` with `f: str -> Right/Left` | `Parser` wraps the internal `(text, pos)` protocol | Use `Parser.from_function`, `satisfy`, `regex` or combinators. |
| `quotedword` returned `['Hello']` | It returns `'Hello'` | |
| `commaseparated_of(p)` was `sep_by(',', many(p))` | It is `sep_by(char(","), p)` | Pass `many(p).join()` for the old shape with characters. |
| `choice([])` raised `TypeError` | It raises `ValueError` | |
| `from pyparsec import *` also gave you the `string` module | It does not | `import string` yourself. |
| `Right.val0` | Removed | Use `res.value`. |

`between` and `surrounded_by` keep their 0.x behaviour (all three values in the
token list). The new `enclosed(open, p, close)` keeps only the middle value.

## 0.1.0 - 2018-05-17

Initial version (never packaged).
