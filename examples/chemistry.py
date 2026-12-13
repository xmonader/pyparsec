"""Chemical formulas with groups and hydrates: ``H2O``, ``Ca(OH)2``,
``K4[Fe(CN)6]``, ``CuSO4·5H2O``. Gives atom counts and molar mass.

Run it: ``python examples/chemistry.py "Ca(OH)2"``
"""

from __future__ import annotations

import sys
from collections import Counter

from pyparsec import Forward, Parser, char, choice, regex, seq

MASSES = {
    "H": 1.008, "C": 12.011, "N": 14.007, "O": 15.999, "Na": 22.990, "Mg": 24.305,
    "Al": 26.982, "Si": 28.085, "P": 30.974, "S": 32.06, "Cl": 35.45, "K": 39.098,
    "Ca": 40.078, "Fe": 55.845, "Cu": 63.546, "Zn": 65.38, "Ag": 107.868, "Au": 196.967,
}  # fmt: skip

count = regex(r"[1-9][0-9]*", expected="count").map(int)
element: Parser[Counter[str]] = (
    regex(r"[A-Z][a-z]?", expected="element")
    .filter(lambda sym: sym in MASSES, "known element")
    .map(lambda sym: Counter({sym: 1}))
)

formula: Forward[Counter[str]] = Forward()


def _times(c: Counter[str], n: int) -> Counter[str]:
    return Counter({k: v * n for k, v in c.items()})


group = choice([formula.between(char(o), char(c)) for o, c in ("()", "[]")])
unit: Parser[Counter[str]] = seq(element | group, count.optional(1)).starmap(_times)
formula.define(unit.many1().map(lambda parts: sum(parts, Counter())))

hydrate = seq(count.optional(1), formula).starmap(lambda n, f: _times(f, n))
compound: Parser[Counter[str]] = seq(formula, (regex(r"[·.*]").then(hydrate)).many()).starmap(
    lambda f, hs: sum(hs, f)
)


def atoms(text: str) -> dict[str, int]:
    return dict(compound.parse_all(text))


def molar_mass(text: str) -> float:
    return round(sum(MASSES[e] * n for e, n in atoms(text).items()), 3)


if __name__ == "__main__":
    f = sys.argv[1] if len(sys.argv) > 1 else "Ca(OH)2"
    print(atoms(f), f"{molar_mass(f)} g/mol")
