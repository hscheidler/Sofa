"""Guard for the consumer-facing Delivery construction entry point.

The delivery construction seam must keep the documented defaults for a
single-task consumer. This guard builds through Delivery.for_task when that
factory exists and otherwise through the constructor, then drives one
correction transition without touching attributes on the instance.
"""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from diwan import Ledger
from sofa.delivery import Delivery


class DeliveryConstructionGuard(unittest.TestCase):
    @staticmethod
    def _delivery(state, ledger, store, bundles):
        factory = getattr(Delivery, "for_task", None)
        if callable(factory):
            return factory(state, ledger, store, bundles)
        return Delivery(state, ledger, store, bundles, gateway=None, traces=None,
                        transport=None, select_route=None)

    def test_construction_entry_point_enforces_defaults_and_drives_a_transition(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / "state"
            state.mkdir()
            ledger = Ledger.create(Path(tmp) / "ledger.db", 100, 200)
            delivery = self._delivery(state, ledger, object(), {})
            self.assertIsInstance(delivery, Delivery)
            self.assertEqual(delivery.output_cap, 4096)
            self.assertEqual(delivery.rules, {"allow_crc_skip": False,
                                               "approval_paths": [],
                                               "approval_lines": None})
            task = {"id": "sofa-construction-guard",
                    "metadata": {"sofa": {"delivery": {"round": 0, "cap": 2,
                                                          "head": "a" * 40,
                                                          "history": []}}}}
            with mock.patch("sofa.delivery.persist") as persist:
                delivery.correct(task, "implement", "guard transition")
            meta = task["metadata"]["sofa"]
            self.assertEqual(meta["next_step"], "implement")
            self.assertEqual(meta["delivery"]["round"], 1)
            self.assertEqual(persist.call_count, 1)
