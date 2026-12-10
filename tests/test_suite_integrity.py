"""Guard the configured unit-test discovery itself.

The gate runs ``python -m unittest discover -s tests -p 'test_*.py'``. Two wrong
changes stay green under that command: a test module whose file name escapes the
pattern silently drops out of the suite, and a collected module that only
defines pytest-style ``def test_`` functions collects zero cases. Sandbox
helper scripts are enumerated explicitly; every other file under ``tests/``
must be collected by the configured pattern.
"""

import fnmatch
import re
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
PATTERN = "test_*.py"
CASE_CLASS = re.compile(r"class\s+\w+\((?:unittest\.)?TestCase[\s,)]")
BARE_FUNCTION = re.compile(r"(?m)^\s*(?:async\s+)?def\s+test_\w+\s*\(")

# Scripts the sandbox runners execute directly. The configured discovery does
# not collect them and they define no unittest cases.
HELPERS = frozenset({
    "beads_conformance.py",
    "controller_conformance.py",
    "delivery_conformance.py",
    "experiment_conformance.py",
    "m12_sandbox.py",
    "m13_sandbox.py",
    "m14_real_probe.py",
    "m14_sandbox.py",
    "m15_backup_fixture.py",
    "m15_backup_sandbox.py",
    "m15_sandbox.py",
    "m16_sandbox.py",
    "opencode_conformance.py",
    "planning_conformance.py",
    "project_conformance.py",
    "project_planner_conformance.py",
    "recovery_conformance.py",
    "step_conformance.py",
})


class DiscoveryGuardTests(unittest.TestCase):
    def test_a_test_module_outside_the_discovery_pattern_fails_loudly(self):
        """Every non-helper file under tests/ must match the configured pattern."""
        missed = [
            p.name
            for p in sorted(TESTS.glob("*.py"))
            if not fnmatch.fnmatch(p.name, PATTERN)
            and p.name not in HELPERS
            and p.name != "__init__.py"
        ]
        self.assertEqual(missed, [], f"not collected by {PATTERN}: {', '.join(missed)}")

    def test_a_collected_module_with_only_pytest_style_functions_fails_loudly(self):
        """A collected module must define at least one unittest case."""
        empty = [
            p.name
            for p in sorted(TESTS.glob(PATTERN))
            if BARE_FUNCTION.search(p.read_text(encoding="utf-8"))
            and not CASE_CLASS.search(p.read_text(encoding="utf-8"))
        ]
        self.assertEqual(empty, [], f"collected but no unittest case: {', '.join(empty)}")


if __name__ == "__main__":
    unittest.main()
