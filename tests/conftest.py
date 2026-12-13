from __future__ import annotations

import os
import sys
from pathlib import Path

from hypothesis import settings

# Make the example grammars importable from the tests.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "examples"))

# More examples in CI, where time is cheaper than a missed bug.
settings.register_profile("ci", max_examples=500, deadline=None)
settings.register_profile("dev", max_examples=100, deadline=None)
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "dev"))
