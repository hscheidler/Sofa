"""Editing the project pool budget through the ledger's guarded set_budget entry point."""

import tempfile
import unittest
from pathlib import Path

from diwan import Ledger, units


class SetBudgetTests(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.path = Path(holder.name) / "ledger.db"
        Ledger.create(self.path, 80, 80)
        self.ledger = Ledger(self.path)
        self.addCleanup(self.ledger.close)

    def spend(self, amount):
        with self.ledger.transaction() as db:
            db.execute(
                "INSERT INTO runs(id,item,family,step,pin,period,ceiling,tokens,iterations,state,trace)"
                " VALUES('r1','sofa-budget','sofa-budget','implement','{}',1,0,10,1,'done','trace-1')")
            db.execute(
                "INSERT INTO requests(id,run,route,max_input,max_output,state,receipt,actual,"
                "input,output,cost) VALUES('q1','r1','{}',10,10,'settled','receipt-1','{}',1,1,?)",
                (units(str(amount)),))

    def pool(self):
        with self.ledger.transaction() as db:
            return db.execute("SELECT soft,hard,paused,reset_at,period FROM pool").fetchone()

    def events(self):
        with self.ledger.transaction() as db:
            return [(row["kind"], row["detail"]) for row in
                    db.execute("SELECT kind,detail FROM events ORDER BY rowid")]

    def test_set_budget_updates_limits_and_clears_a_covered_budget_pause(self):
        self.spend(79)
        self.ledger.pause("budget-exhausted")
        result = self.ledger.set_budget("85.50", operator="operator: budget updated")
        self.assertEqual(result, {"soft_usd": 85.5, "hard_usd": 85.5, "spent_usd": 79.0,
                                  "paused": None, "resumed": True})
        row = self.pool()
        self.assertEqual((row["soft"], row["hard"]), (units("85.50"), units("85.50")))
        self.assertIsNone(row["paused"])
        self.assertIsNone(row["reset_at"])
        self.assertEqual(row["period"], 1)
        kinds = [kind for kind, _detail in self.events()]
        self.assertIn("budget", kinds)
        self.assertIn("resume", kinds)
        self.assertIn(("resume", "operator: budget updated"), self.events())

    def test_set_budget_leaves_a_provider_pause_intact(self):
        self.spend(79)
        self.ledger.pause("provider budget-exhausted")
        result = self.ledger.set_budget(85)
        self.assertEqual(result["paused"], "provider budget-exhausted")
        self.assertFalse(result["resumed"])
        self.assertEqual(self.pool()["paused"], "provider budget-exhausted")
        self.assertEqual((self.pool()["soft"], self.pool()["hard"]), (units(85), units(85)))

    def test_set_budget_below_settled_spend_does_not_clear_a_budget_pause(self):
        self.spend(79)
        self.ledger.pause("budget-exhausted")
        result = self.ledger.set_budget(70)
        self.assertEqual(result["paused"], "budget-exhausted")
        self.assertFalse(result["resumed"])
        self.assertEqual(self.pool()["paused"], "budget-exhausted")
        self.assertEqual((self.pool()["soft"], self.pool()["hard"]), (units(70), units(70)))

    def test_set_budget_rejects_non_positive_and_non_numeric_amounts(self):
        for bad in (0, -1, "0", "-5", "abc", "", None, True):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    self.ledger.set_budget(bad)
        self.assertEqual((self.pool()["soft"], self.pool()["hard"]), (units(80), units(80)))


if __name__ == "__main__":
    unittest.main()
