"""protect-tests guard for the new reader touchpoint: Ledger.reserved_with_pending.

The sweep's liveness check (C2) reads the pin a worker map may key, so the
reader must return id, pin and item for reserved runs holding a pending
request only. Wrong change caught: the query drops the pin or item column, or
returns terminal and non-pending rows, so the sweep cannot tell a live worker
keyed by pin item or family from a dead one. Red at base: the reader does not
exist there.
"""

import json
import tempfile
import unittest
from pathlib import Path

from diwan import Ledger, PROJECT_ACTOR

ROUTE = {"provider": "strata", "model": "local-fixture", "version": "fixture", "options": {},
         "input_usd_per_token": 0, "output_usd_per_token": 0, "max_output_tokens": 100}


class ReservedWithPendingReaderTests(unittest.TestCase):
    def test_reader_returns_id_pin_item_for_reserved_runs_with_a_pending_request_only(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "ledger.sqlite"
        ledger = Ledger.create(path, 1, 2)
        self.addCleanup(ledger.close)
        pin = {"item": "reader-item", "family": "fixture-family", "step": "deliver",
               "claim_actor": PROJECT_ACTOR, "routes": [ROUTE], "reserve_usd": 0,
               "tokens": 1000, "iterations": 3}
        run = ledger.admit([pin])
        request = ledger.begin_request(run, ROUTE, 4, 4)
        rows = ledger.reserved_with_pending()
        self.assertEqual([(row["id"], row["item"]) for row in rows], [(run, "reader-item")])
        self.assertEqual(json.loads(rows[0]["pin"])["item"], "reader-item")
        ledger.not_sent(request)
        self.assertEqual(ledger.reserved_with_pending(), [])


if __name__ == "__main__":
    unittest.main()
