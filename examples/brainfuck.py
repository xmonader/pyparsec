"""Brainfuck: parse to a tree of loops (so unmatched brackets are syntax
errors with a position), fold runs like ``+++`` into one instruction, and run.

Run it: ``python examples/brainfuck.py "++++++++[>+++++++++<-]>."``
"""

from __future__ import annotations

import sys
from dataclasses import dataclass

from pyparsec import Forward, Parser, char, regex, skip_many

HELLO = (
    "++++++++[>++++[>++>+++>+++>+<<<<-]>+>+>->>+[<]<-]>>.>---.+++"
    "++++..+++.>>.<-.<.+++.------.--------.>>+.>++."
)


@dataclass(frozen=True)
class Add:
    n: int


@dataclass(frozen=True)
class Move:
    n: int


@dataclass(frozen=True)
class Out:
    pass


@dataclass(frozen=True)
class In:
    pass


@dataclass(frozen=True)
class Loop:
    body: tuple[Op, ...]


Op = Add | Move | Out | In | Loop

comment = skip_many(regex(r"[^+\-<>.,\[\]]+")).hidden()
adds = regex(r"[+\-]+", expected="instruction").map(lambda s: Add(s.count("+") - s.count("-")))
moves = regex(r"[<>]+", expected="instruction").map(lambda s: Move(s.count(">") - s.count("<")))
io = char(".").result(Out()) | char(",").result(In())

ops: Forward[tuple[Op, ...]] = Forward()
loop = ops.between(char("[").skip(comment), char("]").label("']'")).map(Loop)
op: Parser[Op] = (adds | moves | io | loop).skip(comment)
ops.define(op.many().map(tuple))
program: Parser[tuple[Op, ...]] = comment.then(ops)


def run(source: str, stdin: str = "", max_steps: int = 10_000_000) -> str:
    code = program.parse_all(source)
    tape = [0] * 30_000
    ptr = 0
    out: list[str] = []
    inp = iter(stdin)
    steps = 0

    def execute(block: tuple[Op, ...]) -> None:
        nonlocal ptr, steps
        for o in block:
            steps += 1
            if steps > max_steps:
                raise RuntimeError("step limit reached")
            match o:
                case Add(n):
                    tape[ptr] = (tape[ptr] + n) % 256
                case Move(n):
                    ptr += n
                case Out():
                    out.append(chr(tape[ptr]))
                case In():
                    tape[ptr] = ord(next(inp, "\0"))
                case Loop(body):
                    while tape[ptr]:
                        steps += 1
                        if steps > max_steps:
                            raise RuntimeError("step limit reached")
                        execute(body)

    execute(code)
    return "".join(out)


if __name__ == "__main__":
    print(run(sys.argv[1] if len(sys.argv) > 1 else HELLO), end="")
