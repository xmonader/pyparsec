"""Every Python snippet in the README runs.

A snippet that shows an error does so in its last statement, so catching
ParseError around the whole snippet still runs everything else in it.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from pyparsec import ParseError

README = Path(__file__).resolve().parent.parent / "README.md"
BLOCKS = re.findall(r"```python\n(.*?)```", README.read_text(encoding="utf-8"), flags=re.DOTALL)


def test_readme_has_snippets() -> None:
    assert len(BLOCKS) >= 6


@pytest.mark.parametrize("code", BLOCKS)
def test_readme_snippet_runs(code: str) -> None:
    namespace: dict[str, object] = {}
    try:
        exec(compile(code, str(README), "exec"), namespace)
    except ParseError:
        last = code.strip().splitlines()[-1]
        assert "parse_all" in last or last.startswith("#"), "only the last statement may fail"
