"""A Markdown subset to HTML: ATX headings, paragraphs, block quotes, bullet
and numbered lists, fenced code blocks, horizontal rules, and inline
``**strong**``, ``*em*``, ```code```, ``[links](url)`` and backslash escapes.

Run it: ``python examples/markdown_lite.py < README.md``
"""

from __future__ import annotations

import sys
from html import escape

from pyparsec import Forward, Parser, any_char, char, chars, eof, not_followed_by, regex, seq

# --- inline -------------------------------------------------------------------

inline: Forward[str] = Forward()

escaped = char("\\").then(regex(r"[\\`*_{}\[\]()#+\-.!>]")).map(escape)
code_span = regex(r"`([^`\n]+)`", group=1, expected="code").map(lambda s: f"<code>{escape(s)}</code>")


def _wrapped(marker: str, tag: str) -> Parser[str]:
    m = chars(marker)
    inner = (not_followed_by(m).then(inline)).many1().join()
    return inner.between(m, m).map(lambda s: f"<{tag}>{s}</{tag}>")


strong = _wrapped("**", "strong") | _wrapped("__", "strong")
emphasis = _wrapped("*", "em") | _wrapped("_", "em")
link = seq(
    (not_followed_by(char("]")).then(inline)).many1().join().between(char("["), char("]")),
    regex(r"\(([^)\s]+)\)", group=1, expected="(url)"),
).starmap(lambda label, url: f'<a href="{escape(url, quote=True)}">{label}</a>')
plain = regex(r"[^\\`*_\[\]\n]+").map(escape)
stray = any_char.filter(lambda c: c != "\n", "text").map(escape)  # an unmatched * or [ is just text

inline.define(escaped | code_span | strong | emphasis | link | plain | stray)


def render_inline(text: str) -> str:
    return inline.many().join().parse_all(text)


# --- blocks -------------------------------------------------------------------

line_end = char("\n") | eof.result("")
blank_line = regex(r"[ \t]*\n", expected="blank line")
rest = regex(r"[^\n]*")

heading = (
    seq(regex(r"#{1,6}"), regex(r"[ \t]+").then(rest))
    .skip(line_end)
    .starmap(lambda hashes, text: f"<h{len(hashes)}>{render_inline(text.rstrip(' #'))}</h{len(hashes)}>")
)
rule = regex(r"(?:-[ \t]*){3,}\n?|(?:\*[ \t]*){3,}\n?", expected="rule").result("<hr>")
fence = regex(r"```([^\n]*)\n((?:(?!```)[^\n]*\n)*)```[ \t]*\n?", expected="code block")


def _code_block(raw: str) -> str:
    info, _, body = raw[3:].partition("\n")
    body = body.rsplit("```", 1)[0]
    lang = f' class="language-{escape(info.strip())}"' if info.strip() else ""
    return f"<pre><code{lang}>{escape(body)}</code></pre>"


code_block = fence.map(_code_block)


def _list(item_marker: str, tag: str) -> Parser[str]:
    item = regex(item_marker).then(rest).skip(line_end).map(lambda t: f"<li>{render_inline(t)}</li>")
    return item.many1().map(lambda items: f"<{tag}>\n" + "\n".join(items) + f"\n</{tag}>")


bullets = _list(r"[ ]{0,3}[-*+][ \t]+", "ul")
numbered = _list(r"[ ]{0,3}[0-9]+[.)][ \t]+", "ol")
quote_block = (
    (regex(r"> ?").then(rest).skip(line_end))
    .many1()
    .map(lambda lines: "<blockquote>\n" + to_html("\n".join(lines)) + "\n</blockquote>")
)
starts_block = regex(
    r"#{1,6}[ \t]|```|>|[ ]{0,3}(?:[-*+]|[0-9]+[.)])[ \t]|(?:-[ \t]*){3,}$", expected="block"
)
paragraph_line = not_followed_by(blank_line | starts_block).then(regex(r"[^\n]+")).skip(line_end)
paragraph = paragraph_line.many1().map(
    lambda lines: f"<p>{render_inline(' '.join(s.strip() for s in lines))}</p>"
)

block: Parser[str] = heading | code_block | rule | bullets | numbered | quote_block | paragraph
document: Parser[list[str]] = (
    (blank_line.many().then(block)).many().skip(blank_line.many()).skip(regex(r"[ \t]*"))
)


def to_html(markdown: str) -> str:
    return "\n".join(document.parse_all(markdown))


if __name__ == "__main__":
    print(to_html(sys.stdin.read()))
