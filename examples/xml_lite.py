"""An XML subset: elements, attributes, text, self-closing tags, comments,
CDATA and entity references. The closing tag must match the opening one;
``bind`` makes the closing-tag parser from the name just read.

Run it: ``python examples/xml_lite.py '<a x="1"><b>hi &amp; bye</b><c/></a>'``
"""

from __future__ import annotations

import sys
from collections.abc import Generator
from dataclasses import dataclass, field
from typing import Any

from pyparsec import Forward, Parser, char, chars, generate, regex, seq, skip_many

ENTITIES = {"amp": "&", "lt": "<", "gt": ">", "quot": '"', "apos": "'"}


@dataclass
class Element:
    tag: str
    attrs: dict[str, str] = field(default_factory=dict)
    children: list[Element | str] = field(default_factory=list)

    def text(self) -> str:
        return "".join(c if isinstance(c, str) else c.text() for c in self.children)

    def find_all(self, tag: str) -> list[Element]:
        out = [self] if self.tag == tag else []
        for c in self.children:
            if isinstance(c, Element):
                out.extend(c.find_all(tag))
        return out


space = regex(r"\s*")
name = regex(r"[A-Za-z_:][\w:.\-]*", expected="name")
entity = regex(r"&(#x[0-9A-Fa-f]+|#[0-9]+|[A-Za-z]+);", group=1, expected="entity").map(
    lambda e: (
        chr(int(e[2:], 16)) if e.startswith("#x") else chr(int(e[1:])) if e.startswith("#") else ENTITIES[e]
    )
)


def quoted(q: str) -> Parser[str]:
    return (regex(f"[^{q}&<]+") | entity).many().join().between(char(q), char(q))


attribute = seq(name.skip(space).skip(char("=")).skip(space), quoted('"') | quoted("'")).skip(space)
comment = regex(r"<!--[\s\S]*?-->", expected="comment")
cdata = regex(r"<!\[CDATA\[([\s\S]*?)\]\]>", group=1, expected="CDATA")
text = (regex(r"[^<&]+") | entity).many1().join().label("text")

open_tag = regex(r"<([A-Za-z_:][\w:.\-]*)\s*", group=1, expected="element")
element: Forward[Element] = Forward()
content = (
    (comment.result(None) | cdata | text | element).many().map(lambda cs: [c for c in cs if c is not None])
)


def closing(tag: str) -> Parser[str]:
    return chars(f"</{tag}").label(f"</{tag}>").skip(space).skip(char(">"))


@generate
def _element() -> Generator[Parser[Any], Any, Element]:
    # One token for "<name", so "</" falls through to the closing tag's error.
    tag: str = yield open_tag
    attrs: list[tuple[str, str]] = yield attribute.many()
    self_closing: str = yield chars("/>") | char(">")
    if self_closing == "/>":
        return Element(tag, dict(attrs))
    children: list[Element | str] = yield content
    yield closing(tag)
    return Element(tag, dict(attrs), children)


element.define(_element)
prolog = regex(r"<\?xml[^?]*\?>", expected="XML declaration").optional()
document: Parser[Element] = (
    prolog.then(skip_many(regex(r"\s+").hidden() | comment))
    .then(element)
    .skip(skip_many(regex(r"\s+").hidden() | comment))
)


def parse_xml(text: str) -> Element:
    return document.parse_all(text)


if __name__ == "__main__":
    print(parse_xml(sys.argv[1] if len(sys.argv) > 1 else '<a x="1"><b>hi &amp; bye</b><c/></a>'))
