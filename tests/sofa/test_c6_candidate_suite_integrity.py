"""C6 unit guard: every unit module imports and the candidate tree stays lint clean.

The full unfiltered discovery dies on any module that fails to collect. This
sweep asserts each tests/**/test_*.py module imports, then runs the pinned
lint command, so a candidate that breaks collection or lint fails here.
"""

import importlib
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class CandidateSuiteIntegrity(unittest.TestCase):
    def test_every_unit_module_imports_and_the_tree_stays_lint_clean(self):
        broken = []
        for path in sorted((ROOT / "tests").rglob("test_*.py")):
            module = ".".join(path.relative_to(ROOT).with_suffix("").parts)
            try:
                importlib.import_module(module)
            except Exception as exc:
                broken.append(f"{module}: {type(exc).__name__}: {exc}")
        self.assertEqual(broken, [], "full discovery would fail on: " + "; ".join(broken))
        lint = subprocess.run([sys.executable, "-m", "ruff", "check", "."], cwd=ROOT,
                              capture_output=True)
        self.assertEqual(lint.returncode, 0, lint.stdout.decode(errors="replace")[-2000:])
