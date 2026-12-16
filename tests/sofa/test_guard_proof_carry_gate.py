"""Guard-proof carry: only a same-head, same-digest pass proof is replayed.

``Worker.prove_guards`` writes ``impl['guard_proof_carry']`` after each passing proof so an interruption of the
step costs at most the guard in flight. The carry is keyed by the tree HEAD plus a digest of the guard
declarations and of the check command the proof ran, and only a ``pass`` may be replayed; a mismatched key
re-proves every guard. These cases execute that gate: the freshness cases in test_implement.py never seed a
carry, so a regression in the head/digest comparison or in the pass-only filter would leave the suite green
while an unproven guard was recorded as proven.
"""

import unittest

from sofa.implement import Worker

OP = dict(model="deepseek/deepseek-v4.1-flash-1017", verifier_model="z-ai/glm-5.3-flash", output=16384,
          input_usd_per_token=2e-8, output_usd_per_token=2e-7, verifier_input_usd_per_token=4e-8,
          verifier_output_usd_per_token=7.8e-8, owner="vscode", timeout=900)

CASES = ["tests.t.Guard.test_one", "tests.t.Guard.test_two"]


def state():
    return {"impl": {"guards": [{"case": case} for case in CASES]}}


class GuardProofCarryGateTests(unittest.TestCase):
    """The replay gate of ``prove_guards``, driven through the real loop with a stubbed proof run."""

    def worker(self, head="c" * 40):
        w = Worker(".", ".", None, None, OP, {}, {}, {}, "stamp", "step.jsonl", None)
        w.p = {"project": "sofa", "project_checks": {"sofa": {"commands": [
            {"name": "unit-tests", "expect": "full-unfiltered-suite-passed", "cmd": "x"}]}}}
        self.head = head
        w.git = lambda tree, *args: self.head
        self.proved = []

        def fake(tree, guard, unit):
            self.proved.append(guard["case"])
            return {"case": guard["case"], "proof": "pass", "detail": "case failed under the mutation"}
        w.prove_guard = fake
        return w

    def test_a_matching_carry_replays_every_proof_without_calling_prove_guard(self):
        w = self.worker()
        m = state()
        first = w.prove_guards(".", m)
        self.assertEqual([p["case"] for p in first], CASES)
        self.assertEqual(self.proved, CASES)

        def unreachable(*args, **kwargs):
            raise AssertionError("a carried pass proof must be replayed, not re-proved")
        w.prove_guard = unreachable
        second = w.prove_guards(".", m)
        self.assertEqual([p["case"] for p in second], CASES)
        self.assertEqual(second, first)
        self.assertEqual(m["impl"]["guard_proof_carry"]["head"], "c" * 40)

    def test_a_moved_head_re_proves_every_guard(self):
        w = self.worker()
        m = state()
        w.prove_guards(".", m)
        self.head = "d" * 40
        self.proved.clear()
        out = w.prove_guards(".", m)
        self.assertEqual(self.proved, CASES)
        self.assertEqual([p["case"] for p in out], CASES)
        self.assertEqual(m["impl"]["guard_proof_carry"]["head"], "d" * 40)

    def test_a_re_declared_mutation_at_the_same_head_re_proves_every_guard(self):
        w = self.worker()
        m = state()
        w.prove_guards(".", m)
        self.proved.clear()
        m["impl"]["guards"][0]["mutation"] = {"path": "src/sofa/implement.py", "old": "a", "new": "b"}
        w.prove_guards(".", m)
        self.assertEqual(self.proved, CASES)

    def test_a_changed_check_command_re_proves_every_guard(self):
        w = self.worker()
        m = state()
        w.prove_guards(".", m)
        self.proved.clear()
        w.p["project_checks"]["sofa"]["commands"] = [
            {"name": "unit-tests", "expect": "full-unfiltered-suite-passed", "cmd": "y"}]
        w.prove_guards(".", m)
        self.assertEqual(self.proved, CASES)

    def test_a_carried_proof_that_is_not_a_pass_is_never_replayed(self):
        w = self.worker()
        m = state()
        w.prove_guards(".", m)
        carry = m["impl"]["guard_proof_carry"]
        carry["proofs"] = [dict(p, proof="fail") for p in carry["proofs"]]
        self.proved.clear()
        out = w.prove_guards(".", m)
        self.assertEqual(self.proved, CASES)
        self.assertEqual([p["proof"] for p in out], ["pass", "pass"])

    def test_only_passing_proofs_are_written_back(self):
        w = self.worker()
        m = state()

        def fake(tree, guard, unit):
            self.proved.append(guard["case"])
            ok = guard["case"].endswith("test_one")
            return {"case": guard["case"], "proof": "pass" if ok else "fail", "detail": "x"}
        w.prove_guard = fake
        w.prove_guards(".", m)
        carry = m["impl"]["guard_proof_carry"]
        self.assertEqual([p["case"] for p in carry["proofs"]], ["tests.t.Guard.test_one"])
        self.proved.clear()
        out = w.prove_guards(".", m)      # test_one replayed, test_two re-proved
        self.assertEqual(self.proved, ["tests.t.Guard.test_two"])
        self.assertEqual([p["case"] for p in out], CASES)


if __name__ == "__main__":
    unittest.main()
