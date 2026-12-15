"""Registered unit sensors for the delivery gate() routing contract.

The heavy conformance flow in tests/sofa/delivery_conformance.py reaches
Delivery.gate() but is not registered in the unit inventory, so no collected
case covered the person-decision routing. These cases pin the caller-visible
decision record at the boundary the C++ conformance harness consumes, without
importing that harness.

- C4: every question gate() raises reaches a person: exactly one open
  "Sofa decision" manual gate blocking the item, question text preserved,
  decision revision stamped with the delivery head, next_step human-gate.
  The adversarial-review route must keep raising that gate.
- C11: the merge approval stays a direct gate with resume "merge" and the
  delivery record keeps approval_gate equal to the raised decision id.
"""

import unittest
from unittest import mock

from sofa import delivery as delivery_module
from sofa.delivery import Delivery


class PersonGateSensor(unittest.TestCase):
    """C4: a blocked-review question must still reach a person through gate()."""

    def test_gate_sends_every_question_to_a_person_decision(self):
        task = {"id": "chufu_1", "metadata": {"sofa": {
            "delivery": {"head": "h0", "round": 1, "history": []}}}}
        calls = {}

        def fake_open(store, item, run, question, policy, queue, resume):
            calls["args"] = (item, run, question, queue, resume)
            item["metadata"]["sofa"]["decision"] = {
                "id": "gate-1", "state": "waiting", "resume": resume,
                "question": question, "revision": item["metadata"]["sofa"]["delivery"]["head"]}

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
        self.assertIn("Resolve missing review evidence", question)
        self.assertIn("h0", question)
        self.assertEqual(queue, "pull-request")
        self.assertEqual(resume, "adversarial-review")
        m = task["metadata"]["sofa"]
        self.assertEqual(m["next_step"], "human-gate")
        self.assertEqual(m["decision"]["state"], "waiting")
        self.assertEqual(m["decision"]["revision"], "h0")


class MergeApprovalRoutingSensor(unittest.TestCase):
    """C11: the merge approval stays a direct gate and records the approval gate id."""

    def test_merge_approval_opens_direct_gate_and_records_id(self):
        task = {"id": "chufu_2", "metadata": {"sofa": {
            "delivery": {"head": "h1", "round": 0, "history": []}}}}

        def fake_open(store, item, run, question, policy, queue, resume):
            item["metadata"]["sofa"]["decision"] = {
                "id": "gate-2", "state": "waiting", "resume": resume,
                "question": question, "revision": item["metadata"]["sofa"]["delivery"]["head"]}

        with mock.patch.object(delivery_module, "open_decision", side_effect=fake_open), \
                mock.patch.object(delivery_module, "cursor_labels", return_value=[]), \
                mock.patch.object(delivery_module, "persist", create=True):
            worker = mock.create_autospec(Delivery, instance=True)
            worker.store = mock.Mock()
            worker.bundles = {"implement": {"policy": {}}}
            Delivery.gate(worker, task, "merge", "Approve reviewed candidate")
        m = task["metadata"]["sofa"]
        self.assertEqual(m["next_step"], "human-gate")
        self.assertEqual(m["decision"]["resume"], "merge")
        self.assertEqual(m["decision"]["revision"], "h1")
        self.assertIn("Approve reviewed candidate", m["decision"]["question"])
        self.assertEqual(m["delivery"]["approval_gate"], "gate-2")


if __name__ == "__main__":
    unittest.main()
