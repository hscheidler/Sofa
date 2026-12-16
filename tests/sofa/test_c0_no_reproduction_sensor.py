"""Guard for done criterion C0: the reproduce step produced no reproduction sensor.

Criterion C0 records the original reproduction as absent: the reporter's blockage is
reported-only and the change must not add a reproduction test for it. This guard pins
that documented absence, so a later change that files a reproduction test for the
reported-only observation fails here instead of passing.
"""
import unittest
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parents[1]
REPRODUCTION_MODULE = TESTS_DIR / "sofa" / "test_reporter_overnight_blockage_reproduction.py"
# Built from parts so this guard's own source never carries the declaration marker.
DECLARATION = "overnight" + chr(32) + "blockage"


class ReproductionSensorAbsence(unittest.TestCase):
    def test_c0_stays_without_a_reproduction_sensor(self):
        # Criterion C0: absent. Assert the canonical reproduction artifact does not
        # exist and no test module declares the reproduction of the observation.
        self.assertFalse(REPRODUCTION_MODULE.exists(),
                         "criterion C0 forbids adding a reproduction test")
        for module in TESTS_DIR.rglob("*.py"):
            try:
                text = module.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            self.assertNotIn(DECLARATION, text, f"{module} declares a C0 reproduction")


if __name__ == "__main__":
    unittest.main()
