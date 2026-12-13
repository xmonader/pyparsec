"""Email addresses and address lists as they appear in mail headers:
``Ada Lovelace <ada@example.com>, "Smith, J." <j@example.org>, bob@example.net``.

The address grammar is the practical subset of RFC 5322 (dot-atoms and quoted
local parts, no comments or obsolete forms).

Run it: ``python examples/email_address.py 'Ada <ada@example.com>, bob@x.org'``
"""

from __future__ import annotations

import sys
from dataclasses import dataclass

from pyparsec import Parser, char, lexeme, quoted_string, regex, seq, spaces, symbol

atom = regex(r"[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+", expected="address character")
dot_atom = atom.sep_by1(char(".")).join(".")
local_part = dot_atom | quoted_string('"').map(lambda s: '"' + s.replace('"', '\\"') + '"')
label = regex(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", expected="domain label")
domain = (
    label.sep_by1(char("."))
    .filter(lambda parts: len(parts) >= 2, "domain with a dot")
    .join(".")
    .map(str.lower)
)

addr_spec: Parser[str] = seq(local_part, char("@").then(domain)).starmap(lambda local, dom: f"{local}@{dom}")


@dataclass(frozen=True)
class Mailbox:
    name: str | None
    address: str

    def __str__(self) -> str:
        return f"{self.name} <{self.address}>" if self.name else self.address


phrase_word = regex(r"[^\s<>,\"@]+", expected="name")
display_name = lexeme(quoted_string('"')) | lexeme(phrase_word).many1().join(" ")
angle_addr = addr_spec.between(symbol("<"), symbol(">"))

mailbox: Parser[Mailbox] = (
    seq(display_name, angle_addr).starmap(Mailbox)
    | angle_addr.map(lambda a: Mailbox(None, a))
    | lexeme(addr_spec).map(lambda a: Mailbox(None, a))
).label("address")

address_list: Parser[list[Mailbox]] = spaces.then(mailbox.sep_by1(symbol(",")))


def parse_address(text: str) -> str:
    return addr_spec.parse_all(text)


def parse_address_list(text: str) -> list[Mailbox]:
    return address_list.parse_all(text)


if __name__ == "__main__":
    for box in parse_address_list(sys.argv[1] if len(sys.argv) > 1 else "Ada <ada@example.com>, bob@x.org"):
        print(box)
