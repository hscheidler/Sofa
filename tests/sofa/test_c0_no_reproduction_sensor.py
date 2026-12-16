"""Guard for done criterion C0: the reproduce step produced no reproduction sensor.

Criterion C0 records the original reproduction as absent: the reporter's blockage is
reported-only and the change must not add a reproduction test for it. This guard pins
that documented absence with two checks: the canonical reproduction module under
tests/sofa/ (its stem is built from parts below) must not exist, and no test module
may reference that stem, so a later change that adds the canonical reproduction
module, or wires it into the suite from any test module, fails here instead of
passing. Prose mentions of the observation are not the sensor and never trip here.
"""
import unittest
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parents[1]
# Built from parts so this guard's own source never carries the sentinel
# contiguously: the scan would otherwise trip on the guard itself.
SENTINEL = "test_reporter_" + "overnight_blockage_reproduction"
REPRODUCTION_MODULE = TESTS_DIR / "sofa" / (SENTINEL + ".py")


class ReproductionSensorAbsence(unittest.TestCase):
    def test_c0_stays_without_a_reproduction_sensor(self):
        # Criterion C0: absent. Assert the canonical reproduction artifact does not
        # exist and no test module references it by its module stem.
        self.assertFalse(REPRODUCTION_MODULE.exists(),
                         "criterion C0 forbids adding a reproduction test")
        for module in TESTS_DIR.rglob("*.py"):
            try:
                text = module.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            self.assertNotIn(SENTINEL, text, f"{module} references a C0 reproduction")


if __name__ == "__main__":
    unittest.main()
