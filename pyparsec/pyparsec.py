"""Compatibility module: ``from pyparsec.pyparsec import ...`` keeps working.

New code should import from :mod:`pyparsec` directly.
"""

from . import *
from . import __all__ as __all__
