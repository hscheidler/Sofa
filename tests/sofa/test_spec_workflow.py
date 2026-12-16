"""Regression guards for the spec workflow: load_profile, resolve_workflow,
approval_gates validation, and the untouched ktlo/merge-approval surfaces.

The spec profile artifacts (config/process/process.spec.yaml,
config/workflows/spec-driven.json) are created by the implement step; every
case here stays green on the protected tree and fails for the named wrong
change, so each criterion keeps exactly one registered guard.
"""
import unittest

from sofa.profile import load_profile
from sofa.project_config import resolve_workflow

ROOT = None


class SpecProfileLoadTests(unittest.TestCase):
    """C1 spec profile loads with approval_gates ['design', 'incremental-design']."""

    def test_spec_profile_loads_with_approval_gates(self):
        p, _ = load_profile(name="spec")
        self.assertEqual(p["project"], "sofa")
        self.assertEqual(p["approval_gates"], ["design", "incremental-design"])

    def test_sofa_profile_has_no_approval_gates_and_still_loads(self):
        p, _ = load_profile(name="sofa")
        self.assertNotIn("approval_gates", p)

    def test_spec_workflow_resolves_profile_and_processes(self):
        from pathlib import Path
        root = Path(__file__).resolve().parents[2]
        resolved = resolve_workflow(root / "config" / "workflows" / "spec-driven.json")
        self.assertEqual(resolved["profile"], "spec")
        for proc in ("enhancement", "internal-defect", "imported-refactoring"):
            self.assertIn(proc, resolved["processes"])

    def test_spec_defect_and_refactoring_graphs_carry_gates(self):
        p, _ = load_profile(name="spec")
        defect = next(proc for proc in p["processes"] if proc["name"] == "internal-defect")
        self.assertEqual(
            [s.strip() for s in defect["graph"].split("->")],
            ["reproduce", "bisect-blame", "diagnostic-coverage", "group-defect-themes",
             "classify", "incremental-design", "define-done", "plan-tasks"])
        refactoring = next(proc for proc in p["processes"] if proc["name"] == "imported-refactoring")
        self.assertEqual(
            [s.strip() for s in refactoring["graph"].split("->")],
            ["classify-indirect", "incremental-design", "define-done", "plan-tasks"])
        for step in ("group-defect-themes", "incremental-design"):
            self.assertIn(step, p["steps"])

    def test_spec_ktlo_graph_matches_sofa_and_gates_exclude_ktlo_steps(self):
        spec, _ = load_profile(name="spec")
        sofa, _ = load_profile(name="sofa")
        ktlo_spec = next(proc for proc in spec["processes"] if proc["name"] == "imported-ktlo")
        ktlo_sofa = next(proc for proc in sofa["processes"] if proc["name"] == "imported-ktlo")
        self.assertEqual(ktlo_spec["graph"], ktlo_sofa["graph"])
        self.assertEqual(spec["steps"]["assess-finding"], sofa["steps"]["assess-finding"])
        self.assertEqual(spec["steps"]["classify-indirect"], sofa["steps"]["classify-indirect"])
        for step in ("assess-finding", "classify-indirect"):
            self.assertNotIn(step, spec["approval_gates"])

    def test_spec_profile_pins_before_merge_human_gate(self):
        p, _ = load_profile(name="spec")
        proc = next(proc for proc in p["processes"] if proc["name"] == "validate-and-merge")
        self.assertEqual(proc.get("before_merge"), "human-gate")


if __name__ == "__main__":
    unittest.main()
