import json
import tempfile
import unittest
from pathlib import Path

from diwan import Ledger, Refused, units


class LedgerRefusalDiagnosticsTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.ledger = Ledger.create(Path(tmp.name) / 'ledger.sqlite', 2, 2)
        self.addCleanup(self.ledger.close)
        self.route = {'provider': 'copilot', 'model': 'priced', 'version': 'fixture', 'options': {},
                      'input_usd_per_token': 1e-6, 'output_usd_per_token': 2e-6,
                      'max_output_tokens': 1000}
        self.run = self.ledger.admit([{
            'item': 'task', 'family': 'parent', 'step': 'implement', 'routes': [self.route],
            'reserve_usd': 1.0, 'tokens': 2500, 'iterations': 3,
        }])

    def refuse(self):
        with self.assertRaises(Refused) as caught:
            self.ledger.begin_request(self.run, self.route, 4000, 200)
        text = str(caught.exception)
        for needle in ('token', '4000', '200', 'tokens_used', '2500', 'ceiling', 'worst'):
            self.assertIn(needle, text)
        return text

    def events(self):
        with self.ledger.transaction() as db:
            rows = db.execute(
                "SELECT detail FROM events WHERE kind='request-refused' ORDER BY rowid").fetchall()
        return [json.loads(row[0]) for row in rows]

    def test_reservation_refusal_message_and_event_carry_the_booking_facts(self):
        self.refuse()
        details = self.events()
        self.assertEqual(len(details), 1)
        detail = details[0]
        worst = (4000 * units(self.route['input_usd_per_token'])
                 + 200 * units(self.route['output_usd_per_token']))
        self.assertEqual(detail['run'], self.run)
        self.assertEqual(detail['step'], 'implement')
        self.assertEqual(detail['max_input'], 4000)
        self.assertEqual(detail['max_output'], 200)
        self.assertEqual(detail['tokens_used'], 0)
        self.assertEqual(detail['tokens_reserve'], 2500)
        self.assertEqual(detail['worst'], worst)
        self.assertEqual(detail['ceiling'], units(1.0))

    def test_three_refusals_are_countable_per_run_and_step_with_run_detail(self):
        for _ in range(3):
            self.refuse()
        details = [detail for detail in self.events()
                   if detail.get('run') == self.run and detail.get('step') == 'implement']
        self.assertEqual(len(details), 3)
        for detail in details:
            self.assertEqual((detail['max_input'], detail['max_output']), (4000, 200))


if __name__ == '__main__':
    unittest.main()
