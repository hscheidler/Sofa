"""Guard for the done criterion that adds no dependency to requirements.txt.

The change promises no new dependency. The pin-shape guards in
tests/sofa/test_requirements_pins.py check bounds and ordering and accept any
additional well-pinned line, so the declared set itself was unpinned; a new
dependency line for this change must fail here.
"""
import unittest
from pathlib import Path

REQUIREMENTS = Path(__file__).resolve().parents[2] / "requirements.txt"
DECLARED = ["PyYAML>=6.0.2,<7", "ruff>=0.6,<1", "mypy>=1.11,<2"]


class DependencySetPin(unittest.TestCase):
    def test_the_declared_dependency_set_gains_no_entry(self):
        # Criterion C15: no new dependency in requirements.txt. Assert the declared
        # set exactly, ignoring comments and blank lines only.
        lines = [line.strip() for line in REQUIREMENTS.read_text(encoding="utf-8").splitlines()
                 if line.strip() and not line.lstrip().startswith("#")]
        self.assertEqual(lines, DECLARED)


if __name__ == "__main__":
    unittest.main()
