"""Sibling test modules import each other by bare name (``from test_runner import ...``).

Make this directory importable so those imports resolve when the suite runs as
``tests.sofa.<module>``.
"""

import sys
from pathlib import Path

_HERE = str(Path(__file__).resolve().parent)
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
