"""Guards for the retrospective scan contract.

The guarded module is created by the later implement step, so every case
imports it lazily inside the case body: collecting this file never breaks
the suite before the change exists. At the protection base the module is
absent and each case fails on its absent-contract message; that red state
is what the runner diffs against head.
"""

import unittest


def _load(case):
    try:
        from sofa.self_improvement import scan
    except ImportError:
        case.fail(
            "sofa.self_improvement.scan is absent: "
            "the scan contract is not implemented yet"
        )
    return scan


def _retro(**overrides):
    """One published retrospective: blurb fields; 'none' means no finding."""
    base = {
        "step": "plan-tasks",
        "fit": "none",
        "missing": "none",
        "wanted": "none",
        "cost": "none",
        "friction": "none",
        "cheaper": "none",
        "notes": "none",
    }
    base.update(overrides)
    return base


class ScanGuards(unittest.TestCase):
    """One case per done criterion: c1 basic, c2 idempotent, c8 purity."""

    def test_c1_scan_basic(self):
        scan = _load(self)
        empty = scan([], {}, 50)
        self.assertEqual(empty["findings"], [])
        self.assertEqual(empty["next_watermarks"], {})
        fields = {
            "missing": "read the same file twice in one sitting",
            "wanted": "cite file:line for every claim",
            "friction": "the rule forced a second full-suite run",
            "cost": "effort went into re-deriving one decision",
            "cheaper": "unsure",
        }
        one = scan([_retro(**fields)], {}, 50)["findings"]
        two = scan([_retro(**fields), _retro(**fields)], {}, 50)["findings"]
        self.assertGreaterEqual(len(two), 1)
        self.assertEqual(len(one), len(two))

    def test_c2_scan_idempotent(self):
        scan = _load(self)
        retros = [
            _retro(missing="the plan named a file the tree does not have"),
            _retro(wanted="name the rejected option beside each decision"),
        ]
        first = scan(retros, {}, 50)
        self.assertGreaterEqual(len(first["findings"]), 1)
        second = scan(retros, first["next_watermarks"], 50)
        self.assertEqual(second["findings"], [])
        self.assertEqual(second["next_watermarks"], first["next_watermarks"])

    def test_c8_security(self):
        scan = _load(self)
        # Retro text is data: a wrong implementation that evaluates it dies here.
        sneaky = scan([_retro(missing="1/0")], {}, 50)
        self.assertIsInstance(sneaky["findings"], list)
        long_text = "x" * 3000
        bounded = scan([_retro(missing=long_text)], {}, 50)["findings"]
        self.assertGreaterEqual(len(bounded), 1)
        for finding in bounded:
            self.assertLessEqual(len(str(finding.get("title", ""))), 120)
            body = finding.get("description", finding.get("body", ""))
            self.assertLessEqual(len(str(body)), 1000)
        many = [
            _retro(missing=f"distinct finding number {number}")
            for number in range(6)
        ]
        self.assertLessEqual(len(scan(many, {}, 3)["findings"]), 3)

    def test_c2_capped_scan_replays_withheld_tail(self):
        scan = _load(self)
        many = [
            _retro(missing=f"distinct finding number {number}")
            for number in range(6)
        ]
        first = scan(many, {}, 3)
        self.assertEqual(len(first["findings"]), 3)
        emitted = {finding["id"] for finding in first["findings"]}
        all_keys = set(scan(many, {}, 6)["next_watermarks"])
        withheld = all_keys - emitted
        self.assertGreaterEqual(len(withheld), 3)
        # A finding the cap withheld must not be watermarked: that is the loss this pins.
        for key in withheld:
            self.assertNotIn(key, first["next_watermarks"])
        second = scan(many, first["next_watermarks"], 6)
        second_ids = {finding["id"] for finding in second["findings"]}
        self.assertEqual(second_ids, withheld)
        self.assertFalse(second_ids & emitted)

    def test_c2_grown_payload_emits_only_new_finding(self):
        scan = _load(self)
        retros = [
            _retro(missing="one recorded inefficiency"),
            _retro(wanted="one recorded request"),
        ]
        first = scan(retros, {}, 50)
        self.assertEqual(len(first["findings"]), 2)
        grown = [*retros, _retro(missing="a brand new inefficiency text")]
        second = scan(grown, first["next_watermarks"], 50)
        self.assertEqual(len(second["findings"]), 1)
        found = second["findings"][0]
        self.assertEqual(found["field"], "missing")
        self.assertIn("brand new", found["title"])
        self.assertNotIn(found["id"], first["next_watermarks"])
        expected = dict(first["next_watermarks"])
        expected[found["id"]] = 1
        self.assertEqual(second["next_watermarks"], expected)

    def test_c8_invalid_limit_is_refused(self):
        scan = _load(self)
        for bad in (0, -1, True, "3", None):
            with self.assertRaises(ValueError):
                scan([_retro(missing="a finding that must not be swallowed")], {}, bad)

    def test_c5_self_improvement_compute_steps_are_bound(self):
        """c5: planner binds self-improvement compute legs; others stay dropped."""
        import sys
        from unittest.mock import patch

        from sofa import project_planner

        profile = {
            "project": "chufu",
            "processes": [
                {"name": "self-improvement", "in": ["internal-enhancements"],
                 "graph": "scan-retrospectives"},
                {"name": "internal-intake", "in": None, "graph": "classify"},
            ],
            "steps": {"scan-retrospectives": {"mechanism": "compute"},
                      "classify": {"mechanism": "model"}},
        }
        template = {"profile": "chufu",
                    "processes": ["self-improvement", "internal-intake"]}
        bindings = project_planner.Bindings(
            {"timeout": 60}, profile, {}, {}, "stamp", "chufu", "chufu")
        with patch.object(project_planner, "bindings", return_value=bindings), \
                patch.object(project_planner, "project_models", return_value={}):
            emitted = project_planner.steps(
                None, {"models": {}, "skills": {}}, template)
        self.assertIn("self-improvement.scan-retrospectives", emitted)
        spec = emitted["self-improvement.scan-retrospectives"]
        self.assertEqual(spec["type"], "chore")
        self.assertEqual(spec["process"], "self-improvement")
        self.assertEqual(spec["stamp"], "stamp")
        self.assertGreaterEqual(spec["timeout_seconds"], 600)
        command = spec["command"]
        self.assertIsInstance(command, list)
        # The isolation scan_command() documents: this interpreter with -I, nothing else.
        self.assertEqual(command[0], sys.executable)
        self.assertEqual(command[1], "-I")
        self.assertTrue(str(command[-2]).endswith("self_improvement.py"))
        self.assertEqual(command[-1], "--scan")
        # A compute leg is not a queue-served model turn.
        self.assertNotIn("queue", spec)
        self.assertNotIn("cursor", spec)
        # Other producers with a non-string `in` stay dropped.
        self.assertNotIn("internal-intake.classify", emitted)
        # The 4x multiplier is pinned apart from the 600s floor: 4*300=1200 > 600.
        slow = project_planner.Bindings(
            {"timeout": 300}, profile, {}, {}, "stamp", "chufu", "chufu")
        with patch.object(project_planner, "bindings", return_value=slow), \
                patch.object(project_planner, "project_models", return_value={}):
            slow_emitted = project_planner.steps(
                None, {"models": {}, "skills": {}}, template)
        self.assertEqual(
            slow_emitted["self-improvement.scan-retrospectives"]["timeout_seconds"], 1200)
        # The carve-out is the list shape the contract names; any other `in` stays
        # dropped, including self-improvement's own declared input.
        junk = {**profile, "processes": [{**profile["processes"][0], "in": None},
                                         profile["processes"][1]]}
        junk_bindings = project_planner.Bindings(
            {"timeout": 60}, junk, {}, {}, "stamp", "chufu", "chufu")
        with patch.object(project_planner, "bindings", return_value=junk_bindings), \
                patch.object(project_planner, "project_models", return_value={}):
            junk_emitted = project_planner.steps(
                None, {"models": {}, "skills": {}}, template)
        self.assertNotIn("self-improvement.scan-retrospectives", junk_emitted)

    def test_c9_full_suite_sensor_is_discovered_unfiltered(self):
        """c9: this guard module is discovered unfiltered and stays lint-clean."""
        import subprocess
        import sys as _sys
        from pathlib import Path

        root = Path(__file__).resolve().parents[2]
        # The full-suite check command (config/process/process.sofa.yaml) discovers
        # tests -p 'test_*.py' unfiltered; this module must stay inside that set,
        # otherwise a red guard here stops failing the project check. `unittest
        # discover` has no --collect-only flag, so the loader is driven in-process:
        # it loads exactly the modules that check loads and runs none of them.
        suite = unittest.defaultTestLoader.discover(str(root / "tests"), pattern="test_*.py",
                                                    top_level_dir=str(root))
        loaded, pending = [], [suite]
        while pending:
            node = pending.pop()
            if isinstance(node, unittest.TestSuite):
                pending.extend(node)
            else:
                loaded.append(node.id())
        self.assertIn("tests.sofa.test_self_improvement.ScanGuards."
                      "test_c5_self_improvement_compute_steps_are_bound", loaded)
        lint = subprocess.run(
            [_sys.executable, "-m", "ruff", "check", str(Path(__file__))],
            cwd=root, capture_output=True, text=True)
        self.assertEqual(lint.returncode, 0, lint.stdout[-2000:])
        source = Path(__file__).read_text(encoding="utf-8")
        self.assertIn("test_c5_self_improvement_compute_steps_are_bound", source)
        self.assertIn("self-improvement.scan-retrospectives", source)
