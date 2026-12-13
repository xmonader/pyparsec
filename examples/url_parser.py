"""URLs split into scheme, user info, host, port, path, query and fragment,
with percent-decoding. Covers the common shapes from RFC 3986.

Run it: ``python examples/url_parser.py "https://user@example.com:8080/a/b?x=1&y=2#top"``
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from urllib.parse import unquote

from pyparsec import Parser, char, chars, regex, seq

scheme = regex(r"[A-Za-z][A-Za-z0-9+.\-]*", expected="scheme").map(str.lower).skip(chars("://"))
userinfo = regex(r"[^@/?#\s]*", expected="user info").skip(char("@"))
ipv6_host = regex(r"\[[0-9A-Fa-f:.]+\]", expected="IPv6 address")
reg_host = regex(r"[^:/?#\s\[\]@]+", expected="host").map(str.lower)
port = (
    char(":")
    .then(regex(r"[0-9]{1,5}", expected="port").map(int))
    .filter(lambda p: p <= 65535, "port 0-65535")
)
path = regex(r"/[^?#\s]*", expected="path").map(unquote)

pair = seq(regex(r"[^=&#\s]*"), char("=").then(regex(r"[^&#\s]*")).optional("")).starmap(
    lambda k, v: (unquote(k.replace("+", " ")), unquote(v.replace("+", " ")))
)
query = char("?").then(pair.sep_by(char("&")))
fragment = char("#").then(regex(r"\S*")).map(unquote)


@dataclass(frozen=True)
class URL:
    scheme: str
    user: str | None
    host: str
    port: int | None
    path: str
    query: list[tuple[str, str]] = field(default_factory=list)
    fragment: str | None = None


url: Parser[URL] = seq(
    scheme,
    userinfo.optional(None),
    ipv6_host | reg_host,
    port.optional(None),
    path.optional("/"),
    query.optional([]),
    fragment.optional(None),
).starmap(URL)


def parse_url(text: str) -> URL:
    return url.parse_all(text)


if __name__ == "__main__":
    print(parse_url(sys.argv[1] if len(sys.argv) > 1 else "https://user@example.com:8080/a/b?x=1&y=2#top"))
