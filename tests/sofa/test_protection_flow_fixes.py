"""Regression guards for the protection flow that stalled the factory.

The protect-tests contract used to omit the top-level evidence field its validator requires, so
models that returned the documented unguardable details inside the payload were rejected forever
through the same-session repair loop. The differential guard proof also crashed when a recorded
base or protection commit came from the pre-SHA-256 repository, or when the protection head was
HEAD and the old base was unavailable.
"""

import unittest

from diwan import Refused
from sofa.delivery import DELIVERY_CONTRACTS
from sofa.implement import Worker, validate_model_output


class ProtectEvidenceContractTests(unittest.TestCase):
    def test_contract_requires_top_level_evidence_for_unprotected_verdicts(self):
        text = DELIVERY_CONTRACTS["protect-tests"]
        self.assertIn("unprotected-with-reasons also return a nonempty top-level evidence string", text)
        self.assertIn("nonempty top-level evidence string", text)

    def test_validator_names_the_missing_top_level_field(self):
        task = {"metadata": {"sofa": {"done_criteria": [], "impl": {}}}}
        out = {"verdict": "unprotected-with-reasons", "guards": [],
               "unguardable": [{"criterion": "c1", "missing_guard": "no harness", "evidence": "details"}]}
        with self.assertRaises(ValueError) as raised:
            validate_model_output("protect-tests", out, task, {})
        self.assertIn("top-level evidence string", str(raised.exception))
        out["evidence"] = "c1 cannot be guarded: no harness exists"
        self.assertIsNone(validate_model_output("protect-tests", out, task, {}))

    def test_validator_rejects_production_edits_for_same_session_repair(self):
        task = {"metadata": {"sofa": {"done_criteria": [], "impl": {}}}}
        out = {"verdict": "protected", "guards": [],
               "edits": [{"path": "src/sofa/report.py", "old": "a", "new": "b"}]}
        with self.assertRaises(ValueError) as raised:
            validate_model_output("protect-tests", out, task, {})
        self.assertIn("protection may only touch tests: src/sofa/report.py", str(raised.exception))
        out["edits"] = [{"path": "tests/sofa/test_x.py", "old": "a", "new": "b"}]
        self.assertIsNone(validate_model_output("protect-tests", out, task, {}))

    def test_contract_states_protection_edits_stay_under_tests(self):
        text = DELIVERY_CONTRACTS["protect-tests"]
        self.assertIn("every edit must stay under tests/", text)
        self.assertIn("production changes belong to implement", text)


class GuardBoundaryResolutionTests(unittest.TestCase):
    HEAD = "a" * 64
    BASE = "b" * 64
    LEGACY = "c" * 40
    UPSTREAM = "d" * 64

    def _worker(self, impl, *, resolved=None):
        worker = Worker(".", ".", None, None, {}, {}, {}, {}, "stamp", "step.jsonl", None)

        def git(tree, *args):
            if args[:1] == ("rev-parse",):
                if args[1:2] == ("HEAD",):
                    return self.HEAD
                if args[1:2] == ("--verify",):
                    target = args[-1]
                    if target.startswith(self.LEGACY) or "missing" in target:
                        raise Refused("unknown revision")
                    return self.HEAD
            raise AssertionError("unexpected git call: %r" % (args,))

        worker.git = git
        worker.diff_base = lambda tree, base, head: resolved
        worker._proof_m = {"impl": impl}
        calls = []

        def differential(tree, guard, unit, boundary, head):
            calls.append((boundary, head))
            return {"proof": "pass", "method": "differential", "detail": "guard failed reverted"}

        worker._differential_proof = differential
        return worker, calls

    def test_missing_legacy_boundary_falls_back_to_the_diff_base(self):
        worker, calls = self._worker(
            {"protection_head": self.LEGACY, "base": self.LEGACY}, resolved=self.UPSTREAM)
        record = worker.prove_guard(".", {"criterion": "C1", "case": "tests.t.G.test_x"}, [])
        self.assertEqual(calls, [(self.UPSTREAM, self.HEAD)])
        self.assertEqual(record["proof"], "pass")

    def test_protection_head_at_head_with_missing_legacy_base_uses_diff_base(self):
        worker, calls = self._worker(
            {"protection_head": self.HEAD, "base": self.LEGACY}, resolved=self.UPSTREAM)
        record = worker.prove_guard(".", {"criterion": "C1", "case": "tests.t.G.test_x"}, [])
        self.assertEqual(calls, [(self.UPSTREAM, self.HEAD)])
        self.assertEqual(record["proof"], "pass")

    def test_valid_base_is_still_preferred_over_a_missing_protection_head(self):
        worker, calls = self._worker(
            {"protection_head": self.LEGACY, "base": self.BASE}, resolved=self.UPSTREAM)
        record = worker.prove_guard(".", {"criterion": "C1", "case": "tests.t.G.test_x"}, [])
        self.assertEqual(calls, [(self.BASE, self.HEAD)])
        self.assertEqual(record["proof"], "pass")


if __name__ == "__main__":
    unittest.main()
