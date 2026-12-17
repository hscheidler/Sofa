"""Registered unit sensor for the person-only refusal of Delivery.gate() (C4/C11 support).

The frozenset PERSON_ONLY_GATES in src/sofa/delivery.py is closed: only a
blocked adversarial review and a merge approval may reach a person. The
positive cases live in tests/sofa/test_gates.py; this module pins the negative
side, so an agent-settleable question routed to gate() fails closed with the
named refusal before any gate is opened or any label is written.
"""

import unittest
from unittest import mock

from diwan import Refused
from sofa import delivery as delivery_module
from sofa.delivery import Delivery


class GateRefusalSensor(unittest.TestCase):
    """A resume outside PERSON_ONLY_GATES is refused, naming the resume value."""

    def test_gate_refuses_non_person_only_resume(self):
        task = {"id": "chufu_3", "metadata": {"sofa": {
            "delivery": {"head": "h2", "round": 0, "history": []}}}}
        with mock.patch.object(delivery_module, "open_decision") as mocked, \
                mock.patch.object(delivery_module, "cursor_labels", return_value=[]), \
                mock.patch.object(delivery_module, "persist", create=True):
            worker = mock.create_autospec(Delivery, instance=True)
            worker.store = mock.Mock()
            worker.bundles = {"implement": {"policy": {}}}
            with self.assertRaises(Refused) as caught:
                Delivery.gate(worker, task, "verify-quality", "Any agent-settleable question")
        self.assertIn("person-only", str(caught.exception))
        self.assertIn("verify-quality", str(caught.exception))
        mocked.assert_not_called()


if __name__ == "__main__":
    unittest.main()
