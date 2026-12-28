'''Differential guards for the decision/native-gate audit and boot reconcile.'''

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from diwan import Ledger
from sofa import recovery as recovery_module
from sofa.candidate_checks import REF
from sofa.decisions import open_decision, tick
from sofa.planning import persist
from sofa.recovery import Recovery
from sofa.storage import Store

POLICY = {'owner': 'operator', 'gate_seconds': 3600}
REVISION = 'a' * 40
DISAGREEMENT = 'decision and native gate disagree'


class DecisionPairDiagnosticsGuardTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.store = Store(self.root)
        self.ledger = Ledger.create(self.root / 'ledger.db', 1, 2)
        with self.ledger.transaction() as db:
            db.execute(
                'CREATE TABLE IF NOT EXISTS deliveries(item TEXT PRIMARY KEY,base TEXT,head TEXT UNIQUE,'
                'repo TEXT,state TEXT,evidence TEXT)')
            db.execute('CREATE TABLE IF NOT EXISTS corrections(item TEXT)')
        (self.root / 'origin.json').write_text(
            json.dumps({'ref': REF, 'base': REVISION}), encoding='utf-8')
        worker = SimpleNamespace(ledger=self.ledger, store=self.store, state=self.root,
                                  actor='sofa-delivery')
        self.recovery = Recovery(worker, stall_seconds=5)

    def tearDown(self):
        self.tmp.cleanup()

    def waiting_waiter(self):
        created = self.store.create(title='Gated task', issue_type='task', metadata={'sofa': {}})
        item = self.store.issue(created['id'])
        open_decision(self.store, item, 'run-1', 'Approve?', POLICY,
                       'internal-issues', 'worktree')
        item['metadata']['sofa']['next_step'] = 'human-gate'
        persist(self.store, item, add=['sofa:waiting'])
        gate = self.store.issue(created['id'])['metadata']['sofa']['decision']['id']
        return created['id'], gate

    def inspect(self):
        with patch.object(recovery_module, 'git', return_value=REVISION):
            return self.recovery.inspect()

    def assert_named_disagreement(self, waiter, gate, *, gate_status, next_step):
        issues = self.inspect()
        self.assertEqual(len(issues), 1, issues)
        issue_id, message = issues[0]
        self.assertEqual(issue_id, waiter)
        self.assertTrue(message.startswith(DISAGREEMENT), message)
        for expected in (f'waiter={waiter}', f'decision={gate}', f'gate={gate}',
                          'decision.state=waiting', f'gate.status={gate_status}',
                          f'next_step={next_step}'):
            self.assertIn(expected, message)

    def test_c1_disagreement_message_names_every_pair_field(self):
        waiter, gate = self.waiting_waiter()
        self.store.resolve_gate(gate, 'approved outside the decision protocol')
        self.assert_named_disagreement(waiter, gate, gate_status='closed', next_step='human-gate')

    def test_c2_conforming_pair_is_clean_and_disagreement_is_named(self):
        waiter, gate = self.waiting_waiter()
        self.assertEqual(self.inspect(), [])
        self.store.resolve_gate(gate, 'approved outside the decision protocol')
        self.assert_named_disagreement(waiter, gate, gate_status='closed', next_step='human-gate')

    def test_f3543e18_c1_close_unwinds_and_reports_and_boot_reconcile_records(self):
        waiter, gate = self.waiting_waiter()
        events = []
        with patch('sofa.activity.activity',
                   lambda event, **fields: events.append(dict(event=event, **fields))):
            self.store.close(waiter, reason='superseded: plan revised')
        closed = self.store.issue(waiter)
        self.assertNotIn('sofa:waiting', closed.get('labels', []))
        self.assertEqual(closed['metadata']['sofa']['decision']['state'], 'superseded')
        self.assertEqual(closed['metadata']['sofa']['decision']['actor'], 'sofa-close')
        self.assertEqual(self.store.issue(gate)['status'], 'closed')
        self.assertTrue(any(e.get('waiter') == waiter and e.get('gate') == gate
                             for e in events), events)

        stale, stale_gate = self.waiting_waiter()
        advanced = self.store.issue(stale)
        advanced['metadata']['sofa']['next_step'] = 'define-done'
        persist(self.store, advanced, add=['sofa:waiting'])
        self.assert_named_disagreement(stale, stale_gate, gate_status='open',
                                        next_step='define-done')
        from sofa import controller
        reconciled = []
        with patch('sofa.activity.activity', lambda *a, **k: None):
            with patch.object(controller, 'activity',
                               lambda event, **fields: reconciled.append(
                                   dict(event=event, **fields))):
                self.assertEqual(controller.reconcile_decisions(self.root), 1)
        repaired = self.store.issue(stale)
        self.assertEqual(repaired['metadata']['sofa']['decision']['state'], 'superseded')
        self.assertEqual(self.store.issue(stale_gate)['status'], 'closed')
        self.assertNotIn('sofa:waiting', repaired.get('labels', []))
        self.assertTrue(any(e.get('waiter') == stale and e.get('gate') == stale_gate
                             for e in reconciled), reconciled)

    def test_f3543e18_c2_tick_repairs_advanced_waiter_and_audit_names_ids(self):
        waiter, gate = self.waiting_waiter()
        advanced = self.store.issue(waiter)
        advanced['metadata']['sofa']['next_step'] = 'define-done'
        persist(self.store, advanced, add=['sofa:waiting'])
        events = []
        with patch('sofa.activity.activity',
                   lambda event, **fields: events.append(dict(event=event, **fields))):
            results = tick(self.store)
        self.assertEqual([r['id'] for r in results], [waiter])
        repaired = self.store.issue(waiter)
        self.assertEqual(repaired['metadata']['sofa']['decision']['state'], 'superseded')
        self.assertEqual(self.store.issue(gate)['status'], 'closed')
        self.assertNotIn('sofa:waiting', repaired.get('labels', []))
        self.assertTrue(any(e.get('waiter') == waiter and e.get('gate') == gate
                             for e in events), events)
        stale, stale_gate = self.waiting_waiter()
        self.store.resolve_gate(stale_gate, 'approved outside the decision protocol')
        self.assert_named_disagreement(stale, stale_gate, gate_status='closed',
                                        next_step='human-gate')
