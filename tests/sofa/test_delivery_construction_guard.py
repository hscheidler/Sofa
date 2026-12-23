"""Guard for the consumer-facing Delivery construction entry point.

The delivery construction seam must keep the documented defaults for a
single-task consumer. This guard builds through Delivery.for_task directly,
then drives one correction transition without touching attributes on the
instance, and checks the optional ports bundle for both accepted shapes.
"""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from diwan import Ledger
from sofa.delivery import Delivery


class _Ports:
    pass


class DeliveryConstructionGuard(unittest.TestCase):
    def _delivery(self, state, ledger, store, bundles, ports=None):
        self.assertTrue(callable(getattr(Delivery, "for_task", None)),
                        "Delivery.for_task documented factory is missing")
        return Delivery.for_task(state, ledger, store, bundles, ports=ports)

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

    def test_ports_mapping_reaches_collaborator_attributes(self):
        gateway, traces, transport, route = object(), object(), object(), object()
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / "state"
            state.mkdir()
            ledger = Ledger.create(Path(tmp) / "ledger.db", 100, 200)
            delivery = self._delivery(state, ledger, object(), {}, {
                "gateway": gateway, "traces": traces, "transport": transport,
                "select_route": route})
            self.assertIs(delivery.gateway, gateway)
            self.assertIs(delivery.traces, traces)
            self.assertIs(delivery.transport, transport)
            self.assertIs(delivery.select_route, route)

    def test_ports_object_reaches_collaborator_attributes(self):
        gateway, traces, transport, route = object(), object(), object(), object()
        ports = _Ports()
        ports.gateway, ports.traces = gateway, traces
        ports.transport, ports.select_route = transport, route
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / "state"
            state.mkdir()
            ledger = Ledger.create(Path(tmp) / "ledger.db", 100, 200)
            delivery = self._delivery(state, ledger, object(), {}, ports)
            self.assertIs(delivery.gateway, gateway)
            self.assertIs(delivery.traces, traces)
            self.assertIs(delivery.transport, transport)
            self.assertIs(delivery.select_route, route)
            partial = self._delivery(state, ledger, object(), {}, {"gateway": gateway})
            self.assertIs(partial.gateway, gateway)
            self.assertIsNone(partial.traces)
            self.assertIsNone(partial.transport)
            self.assertIsNone(partial.select_route)
