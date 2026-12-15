"""Pin the pending stale-drop branch of Worker.prove_guards (src/sofa/implement.py:703-708).

A guard that was red before implementation declares its mutation against code the implement step
rewrites, so a mutation that no longer applies is expected: the feature passing the case proves it,
and the fail record leaves the proofs. An absent preimage is caught earlier, by the mutation_occurs
precheck that records stale-old before any worktree is created (src/sofa/implement.py, prove_guard);
a preimage that is present but whose apply still fails on a PENDING case reaches this branch. That
drop must stay deliberate and scoped - only a PENDING case, and only a fail whose detail says the
mutation did not apply - otherwise a real failed proof is mishandled. It is also never silent: the
record reaches the caller's rejected list tagged did-not-apply, and the production two-arg call
keeps it in the returned proofs relabelled rejected.
"""
import unittest

from sofa.implement import Worker

OP = dict(model="deepseek/deepseek-v4.1-flash-1017", verifier_model="z-ai/glm-5.3-flash", output=16384,
          input_usd_per_token=2e-8, output_usd_per_token=2e-7, verifier_input_usd_per_token=4e-8,
          verifier_output_usd_per_token=7.8e-8, owner="vscode", timeout=900)

STALE_DETAIL = "the declared mutation did not apply: edit preimage is missing or ambiguous"


def worker():
    """The worker() fixture shape of tests/sofa/test_implement.py:28-30; store and ledger go unused."""
    return Worker(".", ".", None, None, OP, {}, {}, {}, "stamp", "step.jsonl", None)


def unit_config():
    """One 'full-unfiltered-suite-passed' unit command, as ProveGuardsTests configures the worker."""
    return {"project": "sofa", "project_checks": {"sofa": {"commands": [
        {"name": "unit-tests", "expect": "full-unfiltered-suite-passed", "cmd": "x"}]}}}


class PendingStaleDropTests(unittest.TestCase):
    """C4, C5 and C6 of task sofa-ca2aaa141a7b577934abeea61104f32b: the drop, its case scope, its limit."""

    def test_pending_case_with_a_stale_mutation_is_attempted_once_and_dropped(self):
        # C4. A pending case whose mutation no longer applies is attempted exactly once, and its fail
        # record leaves the recorded proofs: the feature passing the red-until-implement case proves it,
        # so a misleading 'fail' must not stay in the reviewer's evidence (src/sofa/implement.py:703-708).
        # The drop is never silent: the record reaches the caller's rejected list tagged did-not-apply.
        w = worker()
        w.p = unit_config()
        called = []

        def fake(tree, guard, unit):
            called.append(guard["case"])
            return {"case": guard["case"], "proof": "fail", "detail": STALE_DETAIL}
        w.prove_guard = fake
        m = {"impl": {"guards": [{"case": "tests.t.Guard.test_pending"}],
                      "pending_guard_cases": ["test_pending"]}}
        rejected = []
        self.assertEqual(w.prove_guards(".", m, rejected), [])
        self.assertEqual(called, ["tests.t.Guard.test_pending"])
        self.assertEqual([(r["case"], r["proof"], r["reason"]) for r in rejected],
                         [("tests.t.Guard.test_pending", "rejected", "did-not-apply")])
        # Production path: advance() calls prove_guards(tree, m) with no list, so the same record must
        # stay visible there instead of vanishing - relabelled rejected, never left as a bare 'fail'.
        kept = w.prove_guards(".", m)
        self.assertEqual([(p["case"], p["proof"], p["reason"]) for p in kept],
                         [("tests.t.Guard.test_pending", "rejected", "did-not-apply")])

    def test_the_same_fail_record_is_kept_for_a_non_pending_case(self):
        # C5. The predicate is case-scoped to pending (src/sofa/implement.py:703-707): an identical
        # fail/'did not apply' record for a case NOT in pending_guard_cases is a real failed proof
        # and must stay in the output. The drop must never silently swallow other cases' evidence.
        w = worker()
        w.p = unit_config()

        def fake(tree, guard, unit):
            return {"case": guard["case"], "proof": "fail", "detail": STALE_DETAIL}
        w.prove_guard = fake
        m = {"impl": {"guards": [{"case": "tests.t.Guard.test_other"}],
                      "pending_guard_cases": ["test_pending"]}}
        out = w.prove_guards(".", m)
        self.assertEqual([p["case"] for p in out], ["tests.t.Guard.test_other"])
        self.assertEqual(out[0]["proof"], "fail")

    def test_a_pending_case_with_a_pass_or_weak_proof_is_kept(self):
        # C6. The drop matches only a fail whose detail says the mutation did not apply. A pending
        # case whose mutation still applies (proof pass) or whose suite failed off its own case
        # (proof weak) carries real evidence and must be recorded.
        w = worker()
        w.p = unit_config()

        def fake(tree, guard, unit):
            if guard["case"].endswith("test_pass"):
                return {"case": guard["case"], "proof": "pass",
                        "detail": "the guard case failed under the mutation"}
            return {"case": guard["case"], "proof": "weak",
                    "detail": "the suite failed, but not on the guard's own case"}
        w.prove_guard = fake
        m = {"impl": {"guards": [{"case": "tests.t.Guard.test_pass"},
                                 {"case": "tests.t.Guard.test_weak"}],
                      "pending_guard_cases": ["test_pass", "test_weak"]}}
        out = w.prove_guards(".", m)
        self.assertEqual([(p["case"], p["proof"]) for p in out],
                         [("tests.t.Guard.test_pass", "pass"), ("tests.t.Guard.test_weak", "weak")])

    def test_a_pending_fail_with_another_detail_is_kept(self):
        # C6. The drop matches only a fail whose detail says the mutation did not apply. A pending case that
        # stayed green under its mutation is a real failed proof, not a stale one, and must stay in the
        # recorded proofs so the reviewer can see the guard is not a sensor (src/sofa/implement.py:703-708).
        w = worker()
        w.p = unit_config()

        def fake(tree, guard, unit):
            return {"case": guard["case"], "proof": "fail",
                    "detail": "the guard stayed green under the mutation"}
        w.prove_guard = fake
        m = {"impl": {"guards": [{"case": "tests.t.Guard.test_green"}],
                      "pending_guard_cases": ["test_green"]}}
        out = w.prove_guards(".", m)
        self.assertEqual([(p["case"], p["proof"]) for p in out],
                         [("tests.t.Guard.test_green", "fail")])


if __name__ == "__main__":
    unittest.main()
