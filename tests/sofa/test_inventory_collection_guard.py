"""Guard: inventory collection stays in parity with the executed suite.

InventoryCollectionParityTests derives each module id from a collected case id
by dropping the trailing class and method components (``id.rsplit('.', 2)[0]``),
so a class-level id no longer masquerades as a module. It pins that the real
collector still collects ``tests.sofa.test_promote`` with its
SequentialFanoutGuardTests case and that no module surfaces as an
``unittest.loader._FailedTest`` placeholder.
"""
import unittest
from pathlib import Path

from sofa.implement import Worker

ROOT = Path(__file__).resolve().parents[2]


def collector():
    return Worker(".", ".", None, None, {}, {}, {}, {}, "stamp", "step.jsonl", None)


class InventoryCollectionParityTests(unittest.TestCase):
    def test_no_executed_suite_module_is_a_failed_placeholder_in_inventory_collection_context(self):
        ids = collector().test_inventory(ROOT)
        self.assertTrue(ids, "the collector discovered no cases at all")
        modules = {case_id.rsplit(".", 2)[0] for case_id in ids}
        self.assertIn("tests.sofa.test_promote", modules)
        self.assertIn(
            "tests.sofa.test_promote.SequentialFanoutGuardTests"
            ".test_8_perspectives_run_at_most_one_verifier_turn_in_flight",
            ids)
        self.assertEqual(
            [],
            [case_id for case_id in ids if case_id.startswith("unittest.loader._FailedTest")],
            "no executed suite module may surface as a failed placeholder")

    def test_collector_collects_the_executed_promote_module_not_placeholders(self):
        ids = collector().test_inventory(ROOT)
        self.assertTrue(ids, "the collector discovered no cases at all")
        modules = {case_id.rsplit(".", 2)[0] for case_id in ids}
        self.assertIn("tests.sofa.test_promote", modules)
        self.assertFalse(
            [case_id for case_id in ids if case_id.startswith("unittest.loader._FailedTest")],
            "inventory collection must not report executed modules as failed placeholders")


if __name__ == "__main__":
    unittest.main()
