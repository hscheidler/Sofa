"""Sofa decision gate sensors (C4, C11).

Delivery.gate() is the single path that hands a question to a person: a
blocked review is unsettleable by a sensor, and a merge approval is an owner
decision. The conformance harness reaches gate() but is not registered in the
unit inventory, so these cases pin the caller-visible decision record at the
boundary the conformance layer consumes.

- C4: the raised question is a person-only question — the question text
  carries the 'Only a person can decide: ' prefix and the recorded head,
  metadata.sofa.decision.only_person is nonempty, and next_step is
  human-gate, with exactly one Sofa decision raised for this exact head.
- C11: the merge approval stays a direct gate: resume is "merge" and the
  delivery record keeps approval_gate equal to the raised decision id, with
  open_decision (src/sofa/decisions.py) as the single gate constructor.
"""

import unittest
from unittest import mock

from sofa import delivery as delivery_module
from sofa.delivery import Delivery


class PersonOnlyGateQuestionTest(unittest.TestCase):
    """C4: a blocked-review question must still reach a person through gate()."""

    def test_person_only_question_opens_gate_with_only_person_line(self):
        task = {"id": "chufu_1", "metadata": {"sofa": {
            "delivery": {"head": "h0", "round": 1, "history": []}}}}
        calls = {}

        def fake_open(store, item, run, question, policy, queue, resume):
            calls["args"] = (item, run, question, queue, resume)
            item["metadata"]["sofa"]["decision"] = {
                "id": "gate-1", "state": "waiting", "resume": resume,
                "question": question,
                "revision": item["metadata"]["sofa"]["delivery"]["head"]}

        with mock.patch.object(delivery_module, "open_decision", side_effect=fake_open) as mocked, \
                mock.patch.object(delivery_module, "cursor_labels", return_value=[]), \
                mock.patch.object(delivery_module, "persist", create=True):
            worker = mock.create_autospec(Delivery, instance=True)
            worker.store = mock.Mock()
            worker.bundles = {"implement": {"policy": {}}}
            Delivery.gate(worker, task, "adversarial-review",
                          "Resolve missing review evidence or worsening findings for")
        mocked.assert_called_once()
        item, run, question, queue, resume = calls["args"]
        self.assertEqual(item["id"], "chufu_1")
        self.assertEqual(run, mock.ANY)
        self.assertTrue(question.startswith("Only a person can decide: "))
        self.assertIn("Resolve missing review evidence", question)
        self.assertIn("h0", question)
        self.assertEqual(queue, "pull-request")
        self.assertEqual(resume, "adversarial-review")
        m = task["metadata"]["sofa"]
        self.assertEqual(m["next_step"], "human-gate")
        self.assertEqual(m["decision"]["state"], "waiting")
        self.assertEqual(m["decision"]["revision"], "h0")
        self.assertTrue(m["decision"]["only_person"])


class MergeApprovalOpenDecisionGuard(unittest.TestCase):
    """C11: the merge approval stays a direct gate built by open_decision."""

    def test_merge_approval_still_constructed_by_open_decision(self):
        task = {"id": "chufu_2", "metadata": {"sofa": {
            "delivery": {"head": "h1", "round": 0, "history": []}}}}

        def fake_open(store, item, run, question, policy, queue, resume):
            item["metadata"]["sofa"]["decision"] = {
                "id": "gate-2", "state": "waiting", "resume": resume,
                "question": question,
                "revision": item["metadata"]["sofa"]["delivery"]["head"]}

        with mock.patch.object(delivery_module, "open_decision", side_effect=fake_open) as mocked, \
                mock.patch.object(delivery_module, "cursor_labels", return_value=[]), \
                mock.patch.object(delivery_module, "persist", create=True):
            worker = mock.create_autospec(Delivery, instance=True)
            worker.store = mock.Mock()
            worker.bundles = {"implement": {"policy": {}}}
            Delivery.gate(worker, task, "merge", "Approve reviewed candidate")
        mocked.assert_called_once()
        m = task["metadata"]["sofa"]
        self.assertEqual(m["next_step"], "human-gate")
        self.assertEqual(m["decision"]["resume"], "merge")
        self.assertEqual(m["decision"]["revision"], "h1")
        self.assertIn("Approve reviewed candidate", m["decision"]["question"])
        self.assertEqual(m["delivery"]["approval_gate"], "gate-2")


if __name__ == "__main__":
    unittest.main()
