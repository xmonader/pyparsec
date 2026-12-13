"""IPv4 addresses and CIDR blocks, checked with ``filter`` so ``256.1.1.1``
fails at the bad octet with a clear message.

Run it: ``python examples/ipv4.py 10.0.0.0/8 10.1.2.3``
"""

from __future__ import annotations

import sys
from dataclasses import dataclass

from pyparsec import Parser, char, regex, seq

octet: Parser[int] = (
    regex(r"[0-9]{1,3}", expected="octet")
    .filter(lambda s: s == "0" or not s.startswith("0"), "octet without leading zeros")
    .map(int)
    .filter(lambda n: n <= 255, "octet 0-255")
)

address: Parser[int] = seq(
    octet, char(".").then(octet), char(".").then(octet), char(".").then(octet)
).starmap(lambda a, b, c, d: (a << 24) | (b << 16) | (c << 8) | d)
prefix_len: Parser[int] = (
    regex(r"[0-9]{1,2}", expected="prefix length").map(int).filter(lambda n: n <= 32, "prefix 0-32")
)


@dataclass(frozen=True)
class Network:
    base: int
    prefix: int

    @property
    def mask(self) -> int:
        return (0xFFFFFFFF << (32 - self.prefix)) & 0xFFFFFFFF

    def __contains__(self, ip: int) -> bool:
        return ip & self.mask == self.base & self.mask

    def __str__(self) -> str:
        return f"{format_ip(self.base & self.mask)}/{self.prefix}"


network: Parser[Network] = seq(address, char("/").then(prefix_len).optional(32)).starmap(Network)


def parse_ip(text: str) -> int:
    return address.parse_all(text)


def parse_network(text: str) -> Network:
    return network.parse_all(text)


def format_ip(ip: int) -> str:
    return ".".join(str((ip >> shift) & 0xFF) for shift in (24, 16, 8, 0))


if __name__ == "__main__":
    net, ip = (sys.argv[1], sys.argv[2]) if len(sys.argv) > 2 else ("10.0.0.0/8", "10.1.2.3")
    print(f"{ip} in {parse_network(net)}: {parse_ip(ip) in parse_network(net)}")
