import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from diwan import Ledger, PROJECT_ACTOR
from sofa import controller


ROUTE = {'provider': 'strata', 'model': 'local', 'version': 'fixture', 'options': {},
         'input_usd_per_token': 0, 'output_usd_per_token': 0, 'max_output_tokens': 100}


class OpenStore:
    def records(self):
        return []

    def issue(self, item):
        return {'status': 'open'}


class DeadDeliveryLedgerWedgeRepro(unittest.TestCase):
    def test_advance_reconciles_reserved_run_without_live_worker(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            root = Path(tmp)
            path = root / 'ledger.sqlite'
            ledger = Ledger.create(path, 1, 1)
            try:
                pin = {'item': 'sofa-dead', 'family': 'sofa-dead', 'step': 'implement',
                       'routes': [ROUTE], 'reserve_usd': 0, 'tokens': 100, 'iterations': 1,
                       'claim_actor': PROJECT_ACTOR, 'process': 'implement', 'version': 'fixture'}
                run = ledger.admit([pin])
                request = ledger.begin_request(run, ROUTE, 4, 4)
                ledger.pause('unreconciled provider request')

                c = controller.Controller.__new__(controller.Controller)
                c.repo = root
                c.env = {}
                c.steps = {}
                c.workers = {}
                c.draining = False
                c.force = False
                c.poll_at = 0
                c.deploy_probe_at = float('inf')
                c.store_at = float('inf')
                c.remediate_at = None
                c.pool_models = set()
                c.reviews_at = float('inf')
                c.decisions_at = float('inf')
                c.cursor_at = float('inf')
                c.trigger_requests = []
                c.route_saturated = {}
                c.last_blocker = None
                c.error = None
                c.idle = True
                c.awake = []
                c.awake_at = float('inf')
                c.last_progress_at = time.time()
                c.max_workers = 1
                c.classifier_max = 1
                c.unavailable = {}
                c.budget_blocked = False
                events = []

                with (
                    patch.object(controller, 'ledger_path', return_value=path),
                    patch.object(controller, '_store', lambda repo: OpenStore()),
                    patch.object(controller, 'activity',
                                 lambda event, **fields: events.append((event, fields))),
                    patch.object(controller.Controller, 'provider_budget', lambda self: None),
                    patch.object(controller.Controller, 'reconcile_budget', lambda self, remaining: None),
                    patch.object(controller.Controller, 'maybe_reconcile_cursors', lambda self: None),
                    patch.object(controller.Controller, 'ordered_steps', lambda self: []),
                    patch.object(controller.Controller, 'check_deadline', lambda self, records=None: None),
                ):
                    c.advance()

                self.assertEqual(ledger.get(run)['state'], 'failed')
                usage = ledger.usage(run)
                self.assertEqual(len(usage), 1)
                self.assertEqual(usage[0]['id'], request)
                self.assertEqual(usage[0]['state'], 'interrupted')
                self.assertIsNone(ledger.paused_reason())
                entries = [entry for event, fields in events
                           if event in ('ledger.blocked', 'ledger.supervision')
                           for entry in fields.get('runs', [])
                           if entry.get('run') == run]
                self.assertEqual(len(entries), 1)
                entry = entries[0]
                self.assertEqual((entry['item'], entry['step'], entry['worker']),
                                 ('sofa-dead', 'implement', 'gone'))
                self.assertGreaterEqual(entry['pending_age_s'], 0)
            finally:
                ledger.close()


if __name__ == '__main__':
    unittest.main()
