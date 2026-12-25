"""Regression guards for the green-build task (t1-t4 diagnostics fix).

One case per protected contract, each named by the wrong change it must
catch. The runner proves every guard differentially: the case passes at
head and fails on the reverted implementation.
"""

import importlib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

RUFF_SUPPRESSION_KEYS = ("ignore", "exclude", "extend-exclude", "extend-ignore", "per-file-ignores")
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


def _suppressions_in(text):
    """Return every suppression header/key a textual table walk can see."""
    hits = []
    for header, lines in _tables(text).items():
        name = header.strip("[]")
        if name.startswith("tool.ruff"):
            keys = RUFF_SUPPRESSION_KEYS
        elif name.startswith("tool.mypy"):
            keys = MYPY_SUPPRESSION_KEYS
        else:
            continue
        leaf = name.rsplit(".", 1)[-1].strip('"')
        if leaf in keys:
            hits.append((header, leaf))
        for line in lines:
            stripped = line.strip()
            for key in keys:
                lhs, sep, _ = stripped.partition("=")
                if sep and lhs.strip() == key:
                    hits.append((header, key))
    return hits


def _parsed(text):
    """Parse the TOML text, or None on a Python without tomllib.

    The textual walk above reads spelling, so an inline key, a nested table
    and a dotted key all look different to it. This one reads meaning: every
    suppression key under tool.ruff or tool.mypy is found wherever the file
    spells it, so a nested form cannot hide behind the pinned select set.
    """
    try:
        import tomllib
    except ImportError:  # Python 3.10 ships no tomllib; the textual walk still covers it.
        return None
    return tomllib.loads(text)


def _walk_parsed(doc):
    """Every suppression key a parsed pyproject.toml holds, as dotted paths."""
    roots = (("tool.ruff", RUFF_SUPPRESSION_KEYS), ("tool.mypy", MYPY_SUPPRESSION_KEYS))
    hits = []

    def check(path):
        for root, keys in roots:
            head = tuple(root.split("."))
            if path[:len(head)] == head and str(path[-1]) in keys:
                hits.append(".".join(str(part) for part in path))

    def walk(node, path):
        if isinstance(node, dict):
            for key, value in node.items():
                child = path + (key,)
                check(child)
                walk(value, child)
        elif isinstance(node, list):
            for value in node:
                walk(value, path)

    walk(doc, ())
    return sorted(hits)


def _sibling_ruff_configs(root):
    """Root and subdirectory ruff configs, each of which narrows the pinned set."""
    return sorted(str(path.relative_to(root)) for path in
                  list(root.rglob("ruff.toml")) + list(root.rglob(".ruff.toml")))


class GreenBuildProtection(unittest.TestCase):
    def test_ruff_and_mypy_tables_gain_no_suppression_keys(self):
        # c9: the pinned gate stays full strength. Silencing t1-t4 diagnostics
        # with ruff ignore/exclude/per-file-ignores keys (inline or nested),
        # a mypy ignore_errors/disable_error_code key or per-module table,
        # or a stray root/subdirectory ruff.toml fails here.
        text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        self.assertEqual(_suppressions_in(text), [],
                         "suppression key or nested table in pyproject.toml")
        parsed = _parsed(text)
        if parsed is not None:
            self.assertEqual(_walk_parsed(parsed), [],
                             "parsed suppression key under tool.ruff / tool.mypy")
        self.assertEqual(_sibling_ruff_configs(ROOT), [],
                         "stray ruff config narrows the pinned set")

    def test_a_nested_suppression_table_is_detected_by_the_sensor(self):
        # A nested table spelling must red the c9 guard. TOML parses
        # [tool.ruff.lint.per-file-ignores] as a nested table, not a flat key;
        # the textual walk must keep that form visible so a silenced diagnostic
        # cannot ship with the pinned select set looking intact.
        nested = ("[tool.ruff]\nselect = [\"E4\"]\n"
                  "[tool.ruff.lint.per-file-ignores]\n"
                  "\"tests/sofa/*\" = [\"F401\"]\n")
        self.assertEqual(_suppressions_in(nested),
                         [("[tool.ruff.lint.per-file-ignores]", "per-file-ignores")])
        mypy = ('[tool.mypy]\nfiles = ["src"]\n'
                '[tool.mypy."tests.sofa.test_self_improvement"]\n'
                'ignore_errors = true\n')
        self.assertEqual(_suppressions_in(mypy),
                         [('[tool.mypy."tests.sofa.test_self_improvement"]', "ignore_errors")])
        # The same two wrong changes spelled as the other TOML forms: the parsed
        # walk must red them, so the nested table and the per-module mypy table
        # are proven by an executed case here, not only by the textual scan above.
        first, second = _parsed(nested), _parsed(mypy)
        if first is not None:
            ruff_hits = _walk_parsed(first)
            self.assertEqual(len(ruff_hits), 1, ruff_hits)
            self.assertIn("per-file-ignores", ruff_hits[0])
        if second is not None:
            mypy_hits = _walk_parsed(second)
            self.assertEqual(len(mypy_hits), 1, mypy_hits)
            self.assertIn("ignore_errors", mypy_hits[0])
        # A later edit could silence a diagnostic with extend-ignore under
        # [tool.ruff.lint] while leaving select unchanged. Both walks must see it.
        extend = ("[tool.ruff]\nselect = [\"E4\"]\n"
                  "[tool.ruff.lint]\nextend-ignore = [\"F401\"]\n")
        self.assertEqual(_suppressions_in(extend),
                         [("[tool.ruff.lint]", "extend-ignore")])
        parsed_extend = _parsed(extend)
        if parsed_extend is not None:
            self.assertEqual(_walk_parsed(parsed_extend),
                             ["tool.ruff.lint.extend-ignore"])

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
