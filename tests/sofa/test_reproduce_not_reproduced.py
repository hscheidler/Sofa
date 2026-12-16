"""A reproduce turn may answer not-reproduced and route to diagnostic-coverage instead of crashing."""

import tempfile
import unittest
from pathlib import Path

from sofa.implement import Worker


class FakeStore:
    def __init__(self):
        self.updates = []

    def update(self, iid, **kwargs):
        self.updates.append((iid, kwargs))


class ReproduceNotReproducedTests(unittest.TestCase):
    def _worker(self, output):
        w = Worker.__new__(Worker)
        w.p = {"steps": {"reproduce": {"not_reproduced_kinds": [
            "missing-information", "environment-mismatch", "not-in-current-build"]}}}
        w.store = FakeStore()
        w.log = lambda *a, **k: None
        w.ensure_worktree = lambda task, m: Path(tempfile.gettempdir())
        w.run_checks = lambda tree: {"passed": True, "checks": []}
        w.test_inventory = lambda tree: []
        w.context = lambda task, m, step, tree: {}
        w.model_turn = lambda task, step, ctx, process=None: (output, object())
        w.finalize = lambda run, out: None
        w.git = lambda tree, *args: ""
        return w

    def test_not_reproduced_routes_to_diagnostic_coverage(self):
        out = {"decision": "not-reproduced", "not_reproduced_kind": "missing-information",
               "edits": [], "scenario": "consumer source absent", "expected": "disabled",
               "observed": "cannot inspect consumer", "diagnostic_gaps": ["name the consumer module"]}
        w = self._worker(out)
        task = {"id": "sofa-1", "labels": ["sofa:q-internal-defects", "sofa:next-reproduce"],
                "metadata": {"sofa": {"next_step": "reproduce"}}}
        state = w.reproduce(task)
        m = task["metadata"]["sofa"]
        self.assertEqual(state, "diagnostic-coverage")
        self.assertEqual(m["reproduction"]["status"], "not-reproduced")
        self.assertEqual(m["reproduction"]["kind"], "missing-information")
        self.assertIn("missing-information", m["reproduction"]["reason"])
        self.assertEqual(m["reproduction"]["diagnostic_gaps"], ["name the consumer module"])
        iid, kwargs = w.store.updates[0]
        self.assertEqual(iid, "sofa-1")
        self.assertIn("sofa:q-unreproducible-defects", kwargs["add"])
        self.assertIn("sofa:next-diagnostic-coverage", kwargs["add"])

    def test_invalid_not_reproduced_kind_is_refused(self):
        out = {"decision": "not-reproduced", "not_reproduced_kind": "made-up",
               "edits": [], "scenario": "x", "expected": "y", "observed": "z", "diagnostic_gaps": []}
        w = self._worker(out)
        task = {"id": "sofa-1", "labels": ["sofa:q-internal-defects", "sofa:next-reproduce"],
                "metadata": {"sofa": {"next_step": "reproduce"}}}
        with self.assertRaises(Exception):
            w.reproduce(task)


if __name__ == "__main__":
    unittest.main()
