"""The validate-and-merge worker: perspective selection and the rework/merge/gate projection."""
import unittest

from sofa.promote import Promoter

OP = dict(model="deepseek/deepseek-v4.1-flash-1017", verifier_model="z-ai/glm-5.3-flash", output=16384,
          input_usd_per_token=2e-8, output_usd_per_token=2e-7, verifier_input_usd_per_token=4e-8,
          verifier_output_usd_per_token=7.8e-8, owner="vscode", timeout=900)


class FakeStore:
    def __init__(self):
        self.calls = []

    def native(self, *args):
        self.calls.append(args)
        return "{}"


def promoter(store=None):
    return Promoter(".", ".", store or FakeStore(), None, OP, {}, {}, {}, "stamp", "x", None)


def item(next_step, labels):
    return {"id": "sofa-1", "labels": labels, "metadata": {"sofa": {"next_step": next_step}}}


class PerspectiveTests(unittest.TestCase):
    def test_perspectives_come_from_risk_and_severity(self):
        w = promoter()
        self.assertEqual(w.perspectives({"assessment": {"change_risk": "low"}})[0],
                         ["review-behavior", "review-test-evidence"])
        names, reviewers = w.perspectives({"assessment": {"change_risk": "low", "severity": "critical"}})
        self.assertEqual(names, ["review-behavior", "review-test-evidence", "review-architecture",
                                 "review-data-durability"])
        self.assertEqual(reviewers, 1)                      # the low-risk cap
        self.assertEqual(w.perspectives({"assessment": {"change_risk": "medium"}})[1], 2)
        self.assertEqual(w.perspectives({"assessment": {"change_risk": "extreme"}})[1], 4)

    def test_defaults_when_unclassified(self):
        names, reviewers = promoter().perspectives({})
        self.assertEqual(names, ["review-behavior", "review-test-evidence"])
        self.assertEqual(reviewers, 1)


class ProjectionTests(unittest.TestCase):
    def test_lgtm_advances_to_merge(self):
        store = FakeStore()
        t = item("adversarial-review", ["sofa:q-pull-request", "sofa:next-adversarial-review"])
        self.assertEqual(promoter(store).project_validate(t, t["metadata"]["sofa"], "merge"), "merge")
        args = store.calls[-1]
        self.assertIn("sofa:next-merge", args)
        self.assertIn("sofa:next-adversarial-review", args)  # the stale cursor is removed
        self.assertIn("--remove-label", args)

    def test_reject_sends_the_task_back_to_implement(self):
        store = FakeStore()
        t = item("adversarial-review", ["sofa:q-pull-request", "sofa:next-adversarial-review"])
        self.assertEqual(promoter(store).project_validate(t, t["metadata"]["sofa"], "implement"), "implement")
        args = store.calls[-1]
        self.assertIn("sofa:q-ready-for-implementation", args)
        self.assertIn("sofa:next-implement", args)
        self.assertIn("--priority", args)                   # urgent rework

    def test_blocked_gates_and_parked_parks(self):
        store = FakeStore()
        t = item("adversarial-review", ["sofa:q-pull-request"])
        self.assertEqual(promoter(store).project_validate(t, t["metadata"]["sofa"], None, gated=True), "human-gate")
        self.assertIn("sofa:waiting", store.calls[-1])
        t2 = item("adversarial-review", ["sofa:q-pull-request"])
        self.assertEqual(promoter(store).project_validate(t2, t2["metadata"]["sofa"], None, parked=True), "parked")
        self.assertIn("sofa:q-failed-work", store.calls[-1])


if __name__ == "__main__":
    unittest.main()
