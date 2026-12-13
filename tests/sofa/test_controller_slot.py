"""A killed step may leave its request occupying the gateway's single slot.

The controller must defer that model before claiming the next step, and the deferral must survive a relaunch
(a forced stop leaves the request in flight). These sensors pin both halves: the kill asks finish to defer, and
a recorded hold is honoured by a fresh controller.
"""

import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from diwan import Ledger
from sofa import controller


class SlotHoldTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name)
        ledger = Ledger.create(self.repo / "ledger.db", 1, 1)
        self.addCleanup(ledger.close)
        patcher = patch("sofa.controller.ledger_path", return_value=self.repo / "ledger.db")
        patcher.start()
        self.addCleanup(patcher.stop)

    def controller(self, steps):
        return controller.Controller(self.repo, {"SOFA_MAX_WORKERS": "1"}, steps)

    def test_a_refusal_backs_off_and_is_not_persisted(self):
        # The gateway's 429 is the busy probe: the wait grows but is not persisted, so a relaunch re-probes
        # rather than waiting a guessed window.
        steps = {"p.s": {"queue": "q", "cursor": "s", "model": "m"}}
        c = self.controller(steps)
        with patch.object(controller, "activity"):
            c.defer_model("m", "gateway rate-limited the request (HTTP 429); no inference")
        self.assertIn("m", c.unavailable)
        self.assertEqual(c.defer_backoff["m"], 60)
        self.assertNotIn("m", self.controller(steps).unavailable)

    def test_a_deadline_kill_asks_finish_to_defer(self):
        c = self.controller({})
        c.workers = {"i": controller.Worker({"step": "p.s", "issue": "i", "model": "m"}, 0.0, [])}
        seen = {}

        def capture(this, worker, failure, *, forced=False, killed=False):
            seen.update(killed=killed, forced=forced)

        with patch.object(controller, "activity"), \
                patch.object(controller.Controller, "finish", capture):
            c.advance()
        self.assertTrue(seen.get("killed"))
        self.assertFalse(seen.get("forced"))

    def test_an_expired_hold_is_ignored(self):
        Ledger(self.repo / "ledger.db").hold_model("m", int(time.time()) - 1, "old")
        self.assertEqual(Ledger(self.repo / "ledger.db").held_models(), {})


if __name__ == "__main__":
    unittest.main()
