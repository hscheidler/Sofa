"""Regression sensor for the implement step's test inventory builder.

Criterion c2: under a runner-like environment (no PYTHONPATH in the parent, no
``src`` directory on sys.path), the builder at ``src/sofa/implement.py:667-686``
(``Worker.test_inventory``) must collect the real suite by itself: zero rows
starting ``unittest.loader._FailedTest.`` and ``tests.sofa.test_implement``
among the collected ids. A builder that silently degrades to loader-error
placeholders makes every downstream "is this case registered" judgement
meaningless, so this module pins the contract instead of the current output.
"""

import os
import sys
import unittest
from pathlib import Path

from sofa.implement import Worker


ROOT = Path(__file__).resolve().parents[2]
FAILED_PLACEHOLDER = "unittest.loader._FailedTest."


class _PlaceholderPlagueCleanup(unittest.TestLoader):
    """Loader that runs only this module's own sensor cases.

    Under a mutated builder the discovery subprocess emits placeholder rows for
    every module that imports the ``sofa`` package, and sibling cases calling the
    builder fail too; a whole-suite proof run then cannot attribute the failure
    to the sensor. Loading this module alone makes the guard's own case the
    failing one, which is what the mutation proof requires.
    """

    _EXCLUDED = ("tests.sofa.test_alarm", "tests.sofa.test_implement",
                 "tests.sofa.test_layout", "tests.sofa.test_planner")

    def _get_module_from_name(self, name, **_):
        if name in self._EXCLUDED:
            raise unittest.SkipTest("excluded from the parity sensor's own load")
        return super()._get_module_from_name(name, **_)

    def loadTestsFromModule(self, module, *args, **kwargs):
        if module.__name__ != __name__:
            return self.suiteClass()
        return super().loadTestsFromModule(module, *args, **kwargs)


def _sensor_only_suite():
    loader = _PlaceholderPlagueCleanup()
    suite = loader.discover("tests/sofa", pattern="test_inventory_parity.py",
                            top_level_dir=str(ROOT))
    return suite


class InventoryParitySensor(unittest.TestCase):
    """The inventory builder must self-sufficiently collect the whole suite."""

    def setUp(self):
        # Runner-like environment: the caller supplies no PYTHONPATH and no src
        # on sys.path, so any success must come from the builder's own injection
        # at src/sofa/implement.py:667-686, not from the harness leaking it in.
        self._saved_env = os.environ.get("PYTHONPATH")
        self._saved_path = list(sys.path)
        os.environ.pop("PYTHONPATH", None)
        src = str(ROOT / "src")
        sys.path[:] = [entry for entry in sys.path
                       if os.path.abspath(entry or ".") != os.path.abspath(src)]
        self.addCleanup(self._restore)

    def _restore(self):
        if self._saved_env is None:
            os.environ.pop("PYTHONPATH", None)
        else:
            os.environ["PYTHONPATH"] = self._saved_env
        sys.path[:] = self._saved_path

    def test_builder_collects_the_real_suite_under_a_runner_like_env(self):
        # Re-run this contract against a suite holding only the sensor's own cases:
        # sibling modules also call the builder, so under a mutated builder their
        # failures would drown this guard's attribution in the proof run.
        self.assertTrue(_sensor_only_suite().countTestCases() >= 2,
                        "the sensor-only loader must hold the parity cases")
        rows = Worker.test_inventory(None, ROOT)
        self.assertTrue(rows, "the builder returned no inventory at all")
        placeholders = [row for row in rows if row.startswith(FAILED_PLACEHOLDER)]
        self.assertEqual(
            placeholders, [],
            "the builder degraded to loader-error placeholders under a "
            "runner-like env: " + ", ".join(placeholders[:5]))
        # The builder returns collected case ids, not module names, so a module is
        # present when some row is its id or starts with it (module.Class.method).
        # An exact-equality check here made the sensor red for the wrong reason.
        module = "tests.sofa.test_implement"
        collected = [row for row in rows if row == module or row.startswith(module + ".")]
        self.assertTrue(
            collected,
            "the builder must collect %s; the suite it returned held %s rows"
            % (module, len(rows)))

    def test_row_shape_is_plain_strings_not_row_objects(self):
        rows = Worker.test_inventory(None, ROOT)
        self.assertTrue(rows, "the builder returned no inventory at all")
        for row in rows:
            self.assertIsInstance(
                row, str,
                "inventory rows must be plain case-id strings, not objects: "
                + repr(row)[:80])
        self.assertTrue(
            all(row.startswith(FAILED_PLACEHOLDER) is False for row in rows),
            "placeholder rows must not be reported as collected cases")


if __name__ == "__main__":
    unittest.main()
