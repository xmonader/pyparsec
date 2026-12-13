# pyparsec examples

Every file here is a complete program. Run one with `python examples/<name>.py`;
most take input as an argument or on stdin and print the result. Each one is
tested in [`tests/test_gallery.py`](../tests/test_gallery.py) and
[`tests/test_examples.py`](../tests/test_examples.py), several against the
standard library with property tests.

New to pyparsec? Start with [`tour.py`](tour.py), then
[`error_messages.py`](error_messages.py).

## Learning the API

| Example | What it shows |
| --- | --- |
| [`tour.py`](tour.py) | One small parser per step, from `char` to `expression` and `Lexer`. |
| [`error_messages.py`](error_messages.py) | `label`, `hidden`, `filter` and `fail` for clear errors, and collecting every error in a file. |
| [`arithmetic.py`](arithmetic.py) | A calculator with `chainl1` and `chainr1`. |
| [`uuid_parser.py`](uuid_parser.py) | `p * n` repetition and the `>>` token list. |
| [`ini_parser.py`](ini_parser.py) | Do-notation with `@generate`. |

## Data formats

| Example | What it shows |
| --- | --- |
| [`json_parser.py`](json_parser.py) | RFC 8259 JSON, checked against `json` with property tests. |
| [`csv_parser.py`](csv_parser.py) | RFC 4180 CSV, checked against the `csv` module. |
| [`toml_lite.py`](toml_lite.py) | Most of TOML, checked against `tomllib` on the project's own `pyproject.toml`. |
| [`xml_lite.py`](xml_lite.py) | Elements, attributes, entities, CDATA; `bind` builds the matching closing tag. |
| [`indentation.py`](indentation.py) | A YAML-like outline where indentation alone shows nesting. |
| [`dotenv.py`](dotenv.py) | `.env` files with quoting, `export` and `${VAR}` expansion. |
| [`markdown_lite.py`](markdown_lite.py) | A Markdown subset rendered to HTML. |

## Identifiers and values

| Example | What it shows |
| --- | --- |
| [`semver.py`](semver.py) | Semantic versions, their ordering, and npm-style ranges like `^1.2 \|\| >=2.4`. |
| [`iso8601.py`](iso8601.py) | Dates, times, offsets and durations, with `filter` rejecting `2023-02-29`. |
| [`ipv4.py`](ipv4.py) | IPv4 addresses and CIDR blocks, with the error at the bad octet. |
| [`url_parser.py`](url_parser.py) | URLs split into parts, with percent-decoding. |
| [`email_address.py`](email_address.py) | Addresses and header address lists with display names. |
| [`roman_numerals.py`](roman_numerals.py) | Roman numerals, rejecting `IIII` and `IC`. |
| [`chemistry.py`](chemistry.py) | Chemical formulas with groups and hydrates, and molar mass. |
| [`cron.py`](cron.py) | Cron schedules and the next time one fires. |
| [`dice.py`](dice.py) | Dice notation like `4d6dl1 + 2`, built with `expression`. |

## Logs, protocols and the shell

| Example | What it shows |
| --- | --- |
| [`access_log.py`](access_log.py) | Apache and Nginx "combined" log lines, and a summary that skips bad lines. |
| [`http_request.py`](http_request.py) | An HTTP/1.1 request head and its `Content-Length` body. |
| [`shell_words.py`](shell_words.py) | POSIX shell word splitting, checked against `shlex`. |
| [`glob_pattern.py`](glob_pattern.py) | Glob patterns with `**` and nested `{a,b}` compiled to regular expressions. |
| [`search_query.py`](search_query.py) | An issue-tracker search box: `label:bug -status:closed OR "on start"`. |

## Languages and interpreters

| Example | What it shows |
| --- | --- |
| [`lisp.py`](lisp.py) | An S-expression reader and a Lisp with closures and tail calls. |
| [`tiny_lang.py`](tiny_lang.py) | An imperative language with functions, built on `Lexer` and `expression`, with runtime errors that give a line and column. |
| [`template_engine.py`](template_engine.py) | A Jinja-like template engine with filters, `if` and `for`. |
| [`sql_select.py`](sql_select.py) | `SELECT` with joins, `GROUP BY` and aggregates, run over lists of dicts. |
| [`regex_engine.py`](regex_engine.py) | A regular-expression engine that compiles to an NFA and never backtracks, checked against `re`. |
| [`brainfuck.py`](brainfuck.py) | Brainfuck parsed into loops, so an unmatched bracket is a syntax error with a position. |
