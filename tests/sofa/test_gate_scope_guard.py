"""Guard for the full-gate task: the unfiltered suite sensor set stays intact.

Carries done criterion C7 (full unfiltered suite, 0 failures): if a test
module stops matching the discovery pattern ``test_*.py`` the suite shrinks
silently and the gate reports green over fewer sensors. This case fails
loudly when that happens, instead of letting coverage drain unnoticed.

What these cases enforce, and nothing more:

- the ruff ``select`` and mypy ``files`` literals in pyproject.toml stay
  pinned, so narrowing either half of the full gate fails here;
- every ``tests/**/test_*.py`` module still on the discovery pattern imports
  and collects at least one counted case, walking the whole ``tests`` tree so
  a sensor moved into a subpackage is still visited;
- ``tests/sofa/test_dashboard.py``, ``tests/sofa/test_project_usage_metavar.py``
  and this file's own canary stay on their registered paths.

Wrong changes caught elsewhere, not here: renaming any other registered module
out of the pattern is caught by tests/sofa/test_suite_integrity.py, and
narrowing the discover pattern in the gate command by
tests/sofa/test_process_check_commands_guard.py.
"""

import os
import unittest

_TESTS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir)


class FullSuiteScopeGuard(unittest.TestCase):
    def test_pinned_ruff_select_and_mypy_files_survive_a_literal_swap(self):
        import pathlib

        root = pathlib.Path(__file__).resolve().parents[2]
        text = (root / "pyproject.toml").read_text()
        self.assertIn(
            'select = ["E4", "E9", "F"]',
            text,
            "the ruff select set at pyproject.toml:18 is pinned; narrowing it "
            "shrinks the lint half of the full gate",
        )
        self.assertIn(
            'files = ["src/sofa", "src/ottoman", "src/diwan"]',
            text,
            "the mypy files list at pyproject.toml:21 is pinned; removing a "
            "directory shrinks the types half of the full gate",
        )

    def test_registered_sensor_modules_stay_on_registered_paths(self):
        import importlib
        import pathlib
        import pkgutil

        import tests as tests_package

        canary = "test_a_registered_module_renamed_out_of_the_pattern_fails_loudly"
        tests_root = pathlib.Path(tests_package.__file__).resolve().parent
        canary_counted = False
        visited = 0
        # walk_packages, not iter_modules: unittest discovery recurses into
        # packages, so a top-level-only walk would never visit a sensor moved
        # into tests/<pkg>/ and the gate would report green over a shrunken
        # suite.
        for module_info in sorted(
            pkgutil.walk_packages([str(tests_root)], prefix="tests."),
            key=lambda info: info.name,
        ):
            dotted = module_info.name
            if not dotted.rsplit(".", 1)[-1].startswith("test_"):
                continue
            visited += 1
            with self.subTest(module=dotted):
                # Import first: a failed import must raise here, because the
                # loader wraps it in a _FailedTest shell that countTestCases()
                # still counts, silently passing the assertion below.
                module = importlib.import_module(dotted)
                cases = unittest.defaultTestLoader.loadTestsFromModule(module)
                self.assertGreaterEqual(
                    cases.countTestCases(),
                    1,
                    f"{dotted} collects no counted case; the full unfiltered "
                    "suite would shrink silently",
                )
                if dotted == "tests.sofa.test_gate_scope_guard":
                    self.assertTrue(
                        any(
                            hasattr(obj, canary)
                            for obj in vars(module).values()
                            if isinstance(obj, type)
                            and issubclass(obj, unittest.TestCase)
                        ),
                        "the canary case must stay on its registered test_ path",
                    )
                    canary_counted = True
        self.assertGreaterEqual(
            visited,
            3,
            "the walk must reach the tests/sofa, tests/install and tests/ottoman "
            "sensor modules; a walk that stops at tests/ visits none and would "
            "report green over a shrunken suite",
        )
        self.assertTrue(
            canary_counted,
            "the canary test_a_registered_module_renamed_out_of_the_pattern_fails_loudly "
            "must stay registered in tests/sofa/test_gate_scope_guard.py",
        )

    def test_a_registered_module_renamed_out_of_the_pattern_fails_loudly(self):
        import tests.sofa.test_suite_integrity as integrity

        pattern_cases = getattr(integrity, "DISCOVERY_PATTERN", None)
        self.assertEqual(
            pattern_cases,
            None,
            "suite integrity exposes its own pattern; wire it here when it does",
        )
        self.assertTrue(
            os.path.isfile(os.path.join(_TESTS_DIR, "sofa", "test_dashboard.py")),
            "the touched sensor module tests/sofa/test_dashboard.py must stay on "
            "its registered path inside the discovery pattern",
        )
        self.assertTrue(
            os.path.isfile(os.path.join(_TESTS_DIR, "sofa", "test_project_usage_metavar.py")),
            "the protected C1 reproduction tests/sofa/test_project_usage_metavar.py "
            "must stay on its registered path inside the discovery pattern",
        )
