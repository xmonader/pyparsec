"""A regular-expression engine: parse a pattern (literals, ``.``, classes
like ``[a-z0-9_]`` and ``[^"]``, ``\\d \\w \\s``, groups, ``|``, ``*``, ``+``,
``?``, ``{m,n}``, ``^`` and ``$``) into a tree, compile it to a Thompson NFA,
and match in linear time, with no catastrophic backtracking.

Run it: ``python examples/regex_engine.py "(a|b)*abb" "aababb"``
"""

from __future__ import annotations

import sys
from dataclasses import dataclass

from pyparsec import Forward, Parser, any_char, char, choice, none_of, regex, seq

# --- syntax tree ------------------------------------------------------------


@dataclass(frozen=True)
class CharSet:
    ranges: tuple[tuple[str, str], ...]
    negated: bool = False

    def matches(self, c: str) -> bool:
        return any(lo <= c <= hi for lo, hi in self.ranges) != self.negated


@dataclass(frozen=True)
class Anchor:
    kind: str  # "^" or "$"


@dataclass(frozen=True)
class Concat:
    parts: tuple[Node, ...]


@dataclass(frozen=True)
class Alt:
    options: tuple[Node, ...]


@dataclass(frozen=True)
class Repeat:
    node: Node
    min: int
    max: int | None


Node = CharSet | Anchor | Concat | Alt | Repeat

ANY = CharSet((("\n", "\n"),), negated=True)  # "." matches anything but a newline
EVERYTHING = CharSet((), negated=True)
DIGIT = CharSet((("0", "9"),))
WORD = CharSet((("a", "z"), ("A", "Z"), ("0", "9"), ("_", "_")))
SPACE = CharSet(((" ", " "), ("\t", "\r")))
CLASSES = {"d": DIGIT, "w": WORD, "s": SPACE}


def _negate(cs: CharSet) -> CharSet:
    return CharSet(cs.ranges, not cs.negated)


SPECIAL = "\\.[]()|*+?{}^$"
escape_class = (
    char("\\")
    .then(regex(r"[dwsDWS]"))
    .map(lambda c: CLASSES[c] if c.islower() else _negate(CLASSES[c.lower()]))
)
escape_char = char("\\").then(any_char).map(lambda c: {"n": "\n", "t": "\t", "r": "\r"}.get(c, c))

# [ ... ] classes
class_char = (char("\\").then(any_char).map(lambda c: {"n": "\n", "t": "\t"}.get(c, c))) | none_of("]\\")
class_item: Parser[tuple[tuple[str, str], ...]] = escape_class.map(lambda cs: cs.ranges) | seq(
    class_char, (char("-").then(class_char)).optional(None)
).starmap(lambda lo, hi: ((lo, hi if hi is not None else lo),)).filter(
    lambda r: r[0][0] <= r[0][1], "range in order"
)
bracket = seq(
    char("[").then(char("^").result(True).optional(False)), class_item.many1().skip(char("]").label("']'"))
).starmap(lambda neg, items: CharSet(tuple(r for item in items for r in item), neg))

pattern: Forward[Node] = Forward()
group = pattern.between(char("(").skip(regex(r"\?:").optional()), char(")").label("')'"))
atom: Parser[Node] = (
    group
    | bracket
    | char(".").result(ANY)
    | char("^").result(Anchor("^"))
    | char("$").result(Anchor("$"))
    | escape_class
    | escape_char.map(lambda c: CharSet(((c, c),)))
    | none_of(SPECIAL, "literal character").map(lambda c: CharSet(((c, c),)))
).label("pattern")

count = regex(r"[0-9]+", expected="count").map(int)
braces = (
    seq(char("{").then(count), (char(",").then(count.optional(None))).optional(-1))
    .skip(char("}"))
    .starmap(lambda m, n: (m, m if n == -1 else n))
    .filter(lambda mn: mn[1] is None or mn[0] <= mn[1], "{min,max} with min <= max")
)
quantifier = choice(
    [char("*").result((0, None)), char("+").result((1, None)), char("?").result((0, 1)), braces]
)


def _quantify(node: Node, quants: list[tuple[int, int | None]]) -> Node:
    for lo, hi in quants:
        node = Repeat(node, lo, hi)
    return node


piece: Parser[Node] = seq(atom, quantifier.many()).starmap(_quantify)
branch: Parser[Node] = piece.many().map(lambda ps: ps[0] if len(ps) == 1 else Concat(tuple(ps)))
pattern.define(branch.sep_by1(char("|")).map(lambda bs: bs[0] if len(bs) == 1 else Alt(tuple(bs))))


def parse_regex(text: str) -> Node:
    return pattern.parse_all(text)


# --- Thompson NFA -----------------------------------------------------------


@dataclass
class Step:
    """Consume one character in ``chars`` and go to ``next``."""

    chars: CharSet
    next: int


@dataclass
class Split:
    """Go to both ``a`` and ``b`` without consuming input."""

    a: int
    b: int


@dataclass
class Assert:
    """Go to ``next`` if the anchor holds here."""

    kind: str
    next: int


@dataclass
class Accept:
    pass


State = Step | Split | Assert | Accept


class NFA:
    """Compiled pattern. Matching tracks the set of live states, so it runs in
    O(len(pattern) * len(text)) time whatever the pattern."""

    def __init__(self, node: Node) -> None:
        self.node = node
        self.states: list[State] = [Accept()]
        self.start = self._build(node, 0)

    def _new(self, s: State) -> int:
        self.states.append(s)
        return len(self.states) - 1

    def _build(self, node: Node, nxt: int) -> int:
        match node:
            case CharSet():
                return self._new(Step(node, nxt))
            case Anchor(kind):
                return self._new(Assert(kind, nxt))
            case Concat(parts):
                for part in reversed(parts):
                    nxt = self._build(part, nxt)
                return nxt
            case Alt(options):
                starts = [self._build(o, nxt) for o in options]
                s = starts[-1]
                for other in reversed(starts[:-1]):
                    s = self._new(Split(other, s))
                return s
            case Repeat(inner, lo, hi):
                if hi is None:
                    loop = self._new(Split(-1, nxt))
                    body = self._build(inner, loop)
                    split = self.states[loop]
                    assert isinstance(split, Split)
                    split.a = body
                    tail = loop
                else:
                    tail = nxt
                    for _ in range(hi - lo):
                        tail = self._new(Split(self._build(inner, tail), nxt))
                for _ in range(lo):
                    tail = self._build(inner, tail)
                return tail
        raise AssertionError(node)  # pragma: no cover

    def _closure(self, ids: list[int], text: str, i: int) -> set[int]:
        seen: set[int] = set()
        stack = list(ids)
        while stack:
            s = stack.pop()
            if s in seen:
                continue
            seen.add(s)
            match self.states[s]:
                case Split(a, b):
                    stack += [a, b]
                case Assert("^", n) if i == 0:
                    stack.append(n)
                case Assert("$", n) if i == len(text):
                    stack.append(n)
                case _:
                    pass
        return seen

    def fullmatch(self, text: str) -> bool:
        current = self._closure([self.start], text, 0)
        for i, c in enumerate(text):
            moves = [
                st.next for s in current if isinstance(st := self.states[s], Step) and st.chars.matches(c)
            ]
            current = self._closure(moves, text, i + 1)
            if not current:
                return False
        return any(isinstance(self.states[s], Accept) for s in current)

    def search(self, text: str) -> bool:
        """Does the pattern match anywhere in ``text``?"""
        anything = Repeat(EVERYTHING, 0, None)
        return NFA(Concat((anything, self.node, anything))).fullmatch(text)


def compile_regex(text: str) -> NFA:
    return NFA(parse_regex(text))


if __name__ == "__main__":
    pat, s = (sys.argv[1], sys.argv[2]) if len(sys.argv) > 2 else ("(a|b)*abb", "aababb")
    print(f"{pat!r} fully matches {s!r}: {compile_regex(pat).fullmatch(s)}")
