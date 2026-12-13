"""The head of an HTTP/1.1 request: request line, headers (with obsolete line
folding) and a ``Content-Length`` body.

Run it: ``printf 'GET / HTTP/1.1\\r\\nHost: x\\r\\n\\r\\n' | python examples/http_request.py``
"""

from __future__ import annotations

import sys
from collections.abc import Generator
from dataclasses import dataclass, field
from typing import Any

from pyparsec import Parser, char, chars, generate, regex, seq

crlf = chars("\r\n").label("CRLF")
method = regex(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+", expected="method")
target = regex(r"[^\s]+", expected="request target")
version = regex(r"HTTP/([0-9])\.([0-9])", expected="HTTP version").map(lambda s: s[5:])

request_line = seq(method.skip(char(" ")), target.skip(char(" ")), version.skip(crlf))

header_name = regex(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+", expected="header name")
header_value_line = regex(r"[^\r\n]*")
continuation = regex(r"[ \t]+").then(header_value_line).skip(crlf)  # obsolete folding
header: Parser[tuple[str, str]] = seq(
    header_name.skip(char(":")).skip(regex(r"[ \t]*")),
    seq(header_value_line.skip(crlf), continuation.many()).starmap(
        lambda first, more: " ".join([first, *more]).strip()
    ),
).starmap(lambda k, v: (k.lower(), v))


@dataclass
class Request:
    method: str
    target: str
    version: str
    headers: dict[str, list[str]] = field(default_factory=dict)
    body: str = ""

    def header(self, name: str) -> str | None:
        values = self.headers.get(name.lower())
        return ", ".join(values) if values else None


def _group(pairs: list[tuple[str, str]]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for k, v in pairs:
        out.setdefault(k, []).append(v)
    return out


@generate
def request() -> Generator[Parser[Any], Any, Request]:
    m, t, v = yield request_line
    pairs: list[tuple[str, str]] = yield header.many()
    headers = _group(pairs)
    yield crlf
    length = int(headers.get("content-length", ["0"])[0])
    body = yield regex(rf"[\s\S]{{{length}}}", expected=f"{length} bytes of body")
    return Request(m, t, v, headers, body)


def parse_request(text: str) -> Request:
    return request.parse_all(text)


if __name__ == "__main__":
    # Read bytes: text mode would turn the protocol's CRLF line ends into "\n".
    print(parse_request(sys.stdin.buffer.read().decode("latin-1")))
