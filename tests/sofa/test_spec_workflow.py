"""Regression guards for the spec workflow: load_profile, resolve_workflow,
approval_gates validation, and the untouched ktlo/merge-approval surfaces.

The spec profile artifacts (config/process/process.spec.yaml,
config/workflows/spec-driven.json) are created by the implement step; every
case here stays green on the protected tree and fails for the named wrong
change, so each criterion keeps exactly one registered guard.
"""
import unittest

from sofa.profile import load_profile, merge_overlay, validate_profile
from sofa.project_config import resolve_workflow


def _vocabulary():
    from pathlib import Path

    from sofa.profile import load_yaml

    root = Path(__file__).resolve().parents[2]
    voc = {}
    for name in ("estimate-bands", "risk", "severity", "priority"):
        data = load_yaml((root / "config" / "process" / (name + ".yaml")).read_bytes())
        voc[name] = data["bands" if name == "estimate-bands" else "levels"]
    return voc


class SpecProfileLoadTests(unittest.TestCase):
    """C1 spec profile loads with approval_gates ['design', 'incremental-design']."""

    def test_spec_profile_loads_with_approval_gates(self):
        p, _ = load_profile(name="spec")
        self.assertEqual(p["project"], "sofa")
        self.assertEqual(p["approval_gates"], ["design", "incremental-design"])
        from sofa.profile import validate_profile
        broken = dict(p, approval_gates=["design", "not-a-step"])
        with self.assertRaises(ValueError):
            validate_profile(broken, _vocabulary())

    def test_sofa_profile_has_no_approval_gates_and_still_loads(self):
        p, _ = load_profile(name="sofa")
        self.assertNotIn("approval_gates", p)
        from sofa.profile import validate_profile
        broken = dict(p, approval_gates=["design"])
        with self.assertRaises(ValueError):
            validate_profile(broken, _vocabulary())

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

    @staticmethod
    def _base():
        """A minimal well-formed base: enough shape for the overlay merge to index."""
        return {"processes": [{"name": "implement", "graph": "implement"}], "steps": {"implement": {}}}

    def test_spec_enhancement_graph_matches_sofa_and_keeps_design_before_classify(self):
        """The overlay overrides no enhancement process, so the merged spec enhancement graph is
        sofa's and keeps design before classify (config/process/process.sofa.yaml:269)."""
        spec, _ = load_profile(name="spec")
        sofa, _ = load_profile(name="sofa")
        spec_enh = next(proc for proc in spec["processes"] if proc["name"] == "enhancement")
        sofa_enh = next(proc for proc in sofa["processes"] if proc["name"] == "enhancement")
        self.assertEqual(spec_enh["graph"], sofa_enh["graph"])
        order = [s.strip() for s in spec_enh["graph"].split("->")]
        self.assertIn("design", order)
        self.assertIn("classify", order)
        self.assertLess(order.index("design"), order.index("classify"))

    def test_spec_overlay_merge_refuses_a_malformed_base_by_name(self):
        """The merge indexes the base, so a base without process names/graphs or without `steps`
        is refused by name, not as a bare KeyError or TypeError."""
        merged = merge_overlay(self._base(),
                               {"base": "sofa", "steps": {"incremental-design": {"skill": "design"}}})
        self.assertEqual(merged["base"], "sofa")
        self.assertIn("incremental-design", merged["steps"])
        for broken in ({"processes": [{"graph": "implement"}], "steps": {}},
                       {"processes": [{"name": "implement"}], "steps": {}},
                       {"processes": [], "steps": {}},
                       {"processes": [{"name": "implement", "graph": "implement"}]},
                       {"processes": "implement", "steps": {}}):
            with self.subTest(broken=broken):
                with self.assertRaisesRegex(ValueError, "spec base profile is malformed"):
                    merge_overlay(broken, {"steps": {}})

    def test_spec_overlay_merge_refuses_a_malformed_overlay_by_name(self):
        """A malformed overlay fails with a named refusal and never half-merges."""
        for overlay, message in (({"processes": [{"name": "nosuch"}], "steps": {}},
                                 "spec profile names an unknown process"),
                                ({"steps": ["incremental-design"]}, "spec profile steps must be a mapping"),
                                ({"processes": "internal-defect", "steps": {}},
                                 "spec profile processes must be a list")):
            with self.subTest(overlay=overlay):
                with self.assertRaisesRegex(ValueError, message):
                    merge_overlay(self._base(), overlay)

    def test_spec_approval_gate_rejection_branches(self):
        """Every approval_gates rejection branch is pinned: duplicate, non-list, empty, non-string,
        undeclared step, and a base-less profile that declares the key."""
        p, _ = load_profile(name="spec")
        voc = _vocabulary()
        for gates in (["design", "design"], "design", [], [""], [1], ["design", "not-a-step"]):
            with self.subTest(gates=gates):
                with self.assertRaises(ValueError):
                    validate_profile(dict(p, approval_gates=gates), voc)
        sofa, _ = load_profile(name="sofa")
        with self.assertRaises(ValueError):
            validate_profile(dict(sofa, approval_gates=["design"]), voc)


if __name__ == "__main__":
    unittest.main()
