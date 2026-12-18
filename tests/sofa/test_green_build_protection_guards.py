"""Regression guards for the green-build task (t1-t4 diagnostics fix).

One case per protected contract, each named by the wrong change it must
catch. The runner proves every guard differentially: the case passes at
head and fails on the reverted implementation.
"""

import importlib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

RUFF_SUPPRESSION_KEYS = ("ignore", "exclude", "extend-exclude", "per-file-ignores")
MYPY_SUPPRESSION_KEYS = ("ignore_errors", "disable_error_code")

FIXTURE_CASES = (
    "test_c1_scan_basic",
    "test_c2_scan_idempotent",
    "test_c8_security",
    "test_c2_capped_scan_replays_withheld_tail",
    "test_c2_grown_payload_emits_only_new_finding",
    "test_c8_invalid_limit_is_refused",
    "test_c5_self_improvement_compute_steps_are_bound",
    "test_c9_full_suite_sensor_is_discovered_unfiltered",
)

PLANNING_META_CASES = (
    "test_the_design_verdict_block_and_sandbox_case_stay_pinned",
    "test_a_define_done_artifact_matches_the_sensor_through_an_annotation",
    "test_rollback_can_only_raise_risk",
    "test_a_plan_task_touchpoint_absent_from_the_snapshot_is_refused",
)


def _tables(text):
    """Split on every table header, nested and [[array]] ones included."""
    tables = {}
    header = None
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("[") and line.endswith("]"):
            header = line
            tables.setdefault(header, [])
        elif header is not None and line:
            tables[header].append(line)
    return tables


class GreenBuildProtection(unittest.TestCase):
    def test_ruff_and_mypy_tables_gain_no_suppression_keys(self):
        # c9: the pinned gate stays full strength. Silencing t1-t4 diagnostics
        # with ruff ignore/exclude/per-file-ignores keys (inline or nested),
        # a mypy ignore_errors/disable_error_code key or per-module table,
        # or a stray root/subdirectory ruff.toml fails here.
        text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        for header, lines in _tables(text).items():
            name = header.strip("[]")
            if name.startswith("tool.ruff"):
                self.assertNotIn(name.rsplit(".", 1)[-1], RUFF_SUPPRESSION_KEYS,
                                 f"suppression table {header} in pyproject.toml")
                for line in lines:
                    for key in RUFF_SUPPRESSION_KEYS:
                        self.assertFalse(line.startswith(key + "="),
                                         f"{header}: {key!r} added: {line!r}")
            if name.startswith("tool.mypy"):
                self.assertNotIn(name.rsplit(".", 1)[-1], MYPY_SUPPRESSION_KEYS,
                                 f"suppression table {header} in pyproject.toml")
                for line in lines:
                    for key in MYPY_SUPPRESSION_KEYS:
                        self.assertFalse(line.startswith(key + "="),
                                         f"{header}: {key!r} added: {line!r}")
        strays = sorted(str(p.relative_to(ROOT)) for p in
                        list(ROOT.rglob("ruff.toml")) + list(ROOT.rglob(".ruff.toml")))
        self.assertEqual(strays, [], f"stray ruff config narrows the pinned set: {strays}")

    def test_self_improvement_fixture_bodies_and_guard_cases_stay_intact(self):
        # c10: the fixture bodies are the differential oracle. Blanking a
        # blurb default or the absent-contract literal, or deleting a
        # ScanGuards case, hides a red state instead of recording it.
        source = (ROOT / "tests/sofa/test_self_improvement.py").read_text(encoding="utf-8")
        for field in ("fit", "missing", "wanted", "cost", "friction", "cheaper", "notes"):
            self.assertIn(f'"{field}": "none",', source, f"_retro default {field}")
        self.assertIn('"step": "plan-tasks",', source)
        for literal in ("sofa.self_improvement.scan is absent: ",
                        "the scan contract is not implemented yet"):
            self.assertIn(literal, source, "_load absent-contract literal")
        module = importlib.import_module("tests.sofa.test_self_improvement")
        for case in FIXTURE_CASES:
            self.assertTrue(callable(getattr(module.ScanGuards, case, None)), case)

    def test_the_environmental_init_case_stays_present_and_unskipped(self):
        # c10: the getpwuid uid-1000 failure is environmental, recorded as
        # such, not papered over with a skip, a stub or a delete.
        module = importlib.import_module("tests.sofa.test_profile")
        case = getattr(module.ProfileTests, "test_sofa_workflow_is_selectable_by_init", None)
        self.assertTrue(callable(case), "environmental init case deleted or renamed")
        self.assertFalse(getattr(case, "__unittest_skip__", False),
                         "environmental init case skipped instead of recorded")
        self.assertIn("binds the Sofa-native workflow", case.__doc__ or "")
        source = (ROOT / "tests/sofa/test_profile.py").read_text(encoding="utf-8")
        self.assertIn('initialize_config(repo, "sofa")', source)

    def test_planning_meta_pin_cases_stay_collected(self):
        # c10: the planning meta pins localize later sandbox reds. Deleting
        # or renaming one case silently drops its sensor.
        module = importlib.import_module("tests.sofa.test_planning")
        for case in PLANNING_META_CASES:
            found = any(callable(getattr(holder, case, None))
                        for holder in (module.PlanningRules, module.CitationGateTests))
            self.assertTrue(found, case)


if __name__ == "__main__":
    unittest.main()
