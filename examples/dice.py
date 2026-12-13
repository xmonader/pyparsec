"""Tabletop dice notation: ``3d6+2``, ``2d20kh1`` (keep highest), ``4d6dl1``
(drop lowest), ``d%`` and sums like ``1d8 + 1d6 - 1``.

The parser builds a small AST; ``roll`` evaluates it with any ``random.Random``,
so results are reproducible with a seed.

Run it: ``python examples/dice.py "4d6dl1 + 2"``
"""

from __future__ import annotations

import random
import sys
from dataclasses import dataclass

from pyparsec import (
    InfixL,
    Parser,
    Prefix,
    char,
    chars,
    choice,
    expression,
    lexeme,
    regex,
    seq,
    spaces,
    symbol,
)

nat = regex(r"[1-9][0-9]*", expected="number").map(int)


@dataclass(frozen=True)
class Dice:
    count: int
    sides: int
    keep: tuple[str, int] | None = None  # ("kh", 1), ("kl", 2), ("dh", 1), ("dl", 1)


@dataclass(frozen=True)
class Const:
    value: int


@dataclass(frozen=True)
class BinOp:
    op: str
    left: Node
    right: Node


@dataclass(frozen=True)
class Neg:
    operand: Node


Node = Dice | Const | BinOp | Neg

sides = char("%").result(100) | nat
keep_rule = seq(choice([chars(k) for k in ("kh", "kl", "dh", "dl", "k", "d")]), nat).starmap(
    lambda rule, n: ("kh" if rule == "k" else "dl" if rule == "d" else rule, n)
)
dice: Parser[Node] = seq(nat.optional(1), char("d").then(sides), keep_rule.optional(None)).starmap(Dice)
term: Parser[Node] = lexeme(dice | nat.map(Const)).label("dice or number")


def _bin(op: str) -> InfixL[Node]:
    def make(a: Node, b: Node) -> Node:
        return BinOp(op, a, b)

    return InfixL(symbol(op).result(make))


def _neg(x: Node) -> Node:
    return Neg(x)


formula: Parser[Node] = spaces.then(
    expression(
        term,
        [
            [Prefix(symbol("-").result(_neg))],
            [_bin("*")],
            [_bin("+"), _bin("-")],
        ],
    )
)


def roll(node: Node, rng: random.Random) -> int:
    match node:
        case Const(v):
            return v
        case Neg(inner):
            return -roll(inner, rng)
        case BinOp(op, a, b):
            x, y = roll(a, rng), roll(b, rng)
            return x + y if op == "+" else x - y if op == "-" else x * y
        case Dice(count, n, keep):
            faces = sorted(rng.randint(1, n) for _ in range(count))
            if keep is not None:
                rule, k = keep
                k = min(k, count)
                faces = {
                    "kh": faces[count - k :],
                    "kl": faces[:k],
                    "dh": faces[: count - k],
                    "dl": faces[k:],
                }[rule]
            return sum(faces)


def bounds(node: Node) -> tuple[int, int]:
    """The smallest and largest possible results."""
    match node:
        case Const(v):
            return v, v
        case Neg(x):
            lo, hi = bounds(x)
            return -hi, -lo
        case BinOp(op, a, b):
            (alo, ahi), (blo, bhi) = bounds(a), bounds(b)
            if op == "+":
                return alo + blo, ahi + bhi
            if op == "-":
                return alo - bhi, ahi - blo
            products = [alo * blo, alo * bhi, ahi * blo, ahi * bhi]
            return min(products), max(products)
        case Dice(count, n, keep):
            kept = count
            if keep is not None:
                rule, k = keep
                kept = min(k, count) if rule in ("kh", "kl") else count - min(k, count)
            return kept, kept * n


def parse_dice(text: str) -> Node:
    return formula.parse_all(text)


if __name__ == "__main__":
    ast = parse_dice(sys.argv[1] if len(sys.argv) > 1 else "4d6dl1 + 2")
    print(ast, "->", roll(ast, random.Random()), "range", bounds(ast))
