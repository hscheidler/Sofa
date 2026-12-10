"""Contract tests for the range pins declared in requirements.txt.

The pinned requirements are the declaration this change introduces: each pin
must stay a two-sided range, and PyYAML must stay the first declared pin.
"""

from __future__ import annotations

import unittest
from pathlib import Path

REQUIREMENTS = Path(__file__).resolve().parent.parent / "requirements.txt"

PYYAML_PIN = "PyYAML>=6.0.2,<7"
RUFF_PIN = "ruff>=0.6,<1"
MYPY_PIN = "mypy>=1.11,<2"


def declared_pins() -> list[str]:
    """Return the requirement lines, in file order, without blanks/comments."""
    text = REQUIREMENTS.read_text(encoding="utf-8")
    return [
        line.strip()
        for line in text.splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]


class RequirementsPinContract(unittest.TestCase):
    def test_promised_ruff_and_mypy_range_pins_are_declared(self) -> None:
        text = REQUIREMENTS.read_text(encoding="utf-8")
        pins = declared_pins()
        self.assertIn(RUFF_PIN, text)
        self.assertIn(MYPY_PIN, text)
        self.assertIn(RUFF_PIN, pins)
        self.assertIn(MYPY_PIN, pins)

    def test_pyyaml_pin_stays_first_and_unchanged(self) -> None:
        self.assertEqual(declared_pins()[0], PYYAML_PIN)

    def test_every_declared_pin_carries_an_upper_bound(self) -> None:
        for pin in declared_pins():
            with self.subTest(pin=pin):
                self.assertIn(">=", pin)
                self.assertIn("<", pin)


if __name__ == "__main__":
    unittest.main()
