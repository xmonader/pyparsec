"""Shell-style glob patterns compiled to regular expressions: ``*``, ``?``,
``**`` (any number of directories), ``[a-z]``, ``[!0-9]`` and ``{a,b}``
alternatives, which may nest.

Run it: ``python examples/glob_pattern.py "src/**/*.{py,pyi}" src/a/b/c.py``
"""

from __future__ import annotations

import re
import sys

from pyparsec import Forward, Parser, any_char, char, chars, none_of, regex, seq

double_star = chars("**/").result("(?:.*/)?") | chars("**").result(".*")
star = char("*").result("[^/]*")
question = char("?").result("[^/]")

class_char = regex(r"\\.").map(lambda s: re.escape(s[1])) | none_of("]\\").map(
    lambda c: "\\" + c if c in "^\\[" else c
)
class_body = seq(char("!").result("^").optional(""), class_char.many1().join()).starmap(
    lambda neg, body: neg + body
)
char_class = class_body.between(char("["), char("]").label("closing ']'")).map(lambda b: f"[{b}]")

pattern: Forward[str] = Forward()
alternative = Forward[str]()
braces = (
    alternative.sep_by1(char(","))
    .between(char("{"), char("}").label("closing '}'"))
    .map(lambda alts: "(?:" + "|".join(alts) + ")")
)
escaped = char("\\").then(any_char).map(re.escape)
literal = none_of("*?[{\\,}").map(re.escape)

piece: Parser[str] = double_star | star | question | char_class | braces | escaped | literal
alternative.define(piece.many().join())
pattern.define((piece | char(",").map(re.escape) | char("}").map(re.escape)).many().join())


def compile_glob(glob: str) -> re.Pattern[str]:
    return re.compile(pattern.parse_all(glob) + r"\Z")


def matches(glob: str, path: str) -> bool:
    return compile_glob(glob).match(path) is not None


if __name__ == "__main__":
    g, p = (sys.argv[1], sys.argv[2]) if len(sys.argv) > 2 else ("src/**/*.{py,pyi}", "src/a/b/c.py")
    print(f"{p!r} matches {g!r}: {matches(g, p)}")
