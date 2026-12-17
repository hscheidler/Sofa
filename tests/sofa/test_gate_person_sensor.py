"""Gate routing sensors: one authoritative facet per registered module.

tests/sofa/test_gates.py pins the adversarial-review person-only question and
the merge approval recording (C4, C11); tests/sofa/test_gate_refusal_sensor.py
pins the fail-closed refusal of a resume outside PERSON_ONLY_GATES. The two
weaker duplicate cases that once lived here were removed (finding
d2e8e68075c607f92009d02932a95be90ae8acf0a8701facf65a3aba6c6c97e1); the module
stays registered, so it must keep at least one counted case
(tests.sofa.test_gate_scope_guard.FullSuiteScopeGuard) and pins the one facet
no other module carries: the merge approval is a person-only question too.
"""

import unittest
from unittest import mock

from sofa import delivery as delivery_module
from sofa.delivery import Delivery


class MergePersonOnlyMarkerSensor(unittest.TestCase):
    """C4: the merge resume is person-only, so its record carries the marker too."""

    def test_merge_gate_records_the_person_only_marker(self):
        task = {"id": "chufu_4", "metadata": {"sofa": {
            "delivery": {"head": "h3", "round": 0, "history": []}}}}

        def fake_open(store, item, run, question, policy, queue, resume):
            item["metadata"]["sofa"]["decision"] = {
                "id": "gate-4", "state": "waiting", "resume": resume,
                "question": question,
                "revision": item["metadata"]["sofa"]["delivery"]["head"]}

        with mock.patch.object(delivery_module, "open_decision",
                               side_effect=fake_open) as mocked, \
                mock.patch.object(delivery_module, "cursor_labels", return_value=[]), \
                mock.patch.object(delivery_module, "persist", create=True):
            worker = mock.create_autospec(Delivery, instance=True)
            worker.store = mock.Mock()
            worker.bundles = {"implement": {"policy": {}}}
            Delivery.gate(worker, task, "merge", "Approve reviewed candidate")
        mocked.assert_called_once()
        m = task["metadata"]["sofa"]
        self.assertEqual(m["next_step"], "human-gate")
        self.assertTrue(m["decision"]["question"].startswith(
            "Only a person can decide: "))
        self.assertTrue(m["decision"]["only_person"])
        self.assertEqual(m["decision"]["only_person"],
                         m["decision"]["question"])


if __name__ == "__main__":
    unittest.main()
