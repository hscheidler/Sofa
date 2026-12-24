"""Sibling test modules import each other by bare name (``from test_runner import ...``).

Make this directory importable so those imports resolve when the suite runs as
``tests.sofa.<module>``.
"""

import sys
from pathlib import Path

_HERE = str(Path(__file__).resolve().parent)
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

# A bare ``python -m unittest tests.sofa.<module>`` puts only the repository root on
# sys.path, so every ``from diwan import ...`` in these modules raised
# ModuleNotFoundError while the configured suite (PYTHONPATH=src) passed. Add the src
# tree as well: the module keeps its own promise, that it imports under whatever
# environment runs it, instead of depending on the caller's PYTHONPATH.
_SRC = str(Path(__file__).resolve().parents[2] / "src")
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)
