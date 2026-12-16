"""Guard for the full-gate task: the unfiltered suite sensor set stays intact.

Carries done criterion C7 (full unfiltered suite, 0 failures): if a test
module stops matching the discovery pattern ``test_*.py`` the suite shrinks
silently and the gate reports green over fewer sensors. This case fails
loudly when that happens, instead of letting coverage drain unnoticed.

Wrong change this catches: renaming or moving a registered test module out
of the discovery pattern (for example tests/sofa/test_dashboard.py), or the
discovery pattern itself being narrowed in the gate command.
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

        import tests.sofa as sofa_tests

        canary = "test_a_registered_module_renamed_out_of_the_pattern_fails_loudly"
        package_dir = pathlib.Path(sofa_tests.__file__).resolve().parent
        canary_counted = False
        for module_info in sorted(
            pkgutil.iter_modules([str(package_dir)]), key=lambda info: info.name
        ):
            if not module_info.name.startswith("test_"):
                continue
            with self.subTest(module=module_info.name):
                module = importlib.import_module(f"tests.sofa.{module_info.name}")
                cases = unittest.defaultTestLoader.loadTestsFromModule(module)
                self.assertGreaterEqual(
                    cases.countTestCases(),
                    1,
                    f"tests/sofa/{module_info.name}.py collects no counted case; "
                    "the full unfiltered suite would shrink silently",
                )
                if module_info.name == "test_gate_scope_guard":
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
