"""Rough throughput of the example JSON parser.

Run: ``python benchmarks/bench_json.py``. Numbers depend on the machine; use
them to compare changes, not as absolute figures.
"""

from __future__ import annotations

import json
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "examples"))

from json_parser import loads


def make_document(n: int, seed: int = 0) -> str:
    rng = random.Random(seed)
    items = [
        {
            "id": i,
            "name": f"item-{i}",
            "price": round(rng.uniform(0, 1000), 2),
            "tags": [rng.choice(["a", "b", "c"]) for _ in range(3)],
            "active": rng.random() < 0.5,
            "meta": None,
        }
        for i in range(n)
    ]
    return json.dumps(items, indent=2)


def main() -> None:
    text = make_document(2000)
    assert loads(text) == json.loads(text)
    runs = 5
    start = time.perf_counter()
    for _ in range(runs):
        loads(text)
    elapsed = (time.perf_counter() - start) / runs
    size_kb = len(text) / 1024
    print(f"{size_kb:.0f} KiB in {elapsed * 1000:.1f} ms -> {size_kb / 1024 / elapsed:.2f} MiB/s")


if __name__ == "__main__":
    main()
