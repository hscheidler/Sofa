"""Guard: inventory collection stays in parity with the executed suite.

InventoryCollectionParityTests derives each module id from a collected case id
by dropping the trailing class and method components (``id.rsplit('.', 2)[0]``),
so a class-level id no longer masquerades as a module. It pins that the real
collector still collects ``tests.sofa.test_promote`` with its
SequentialFanoutGuardTests case and that no module surfaces as an
``unittest.loader._FailedTest`` placeholder.
"""
import types
import unittest
from pathlib import Path
from unittest import mock

from sofa import implement
from sofa.implement import Worker

ROOT = Path(__file__).resolve().parents[2]


def collector():
    return Worker(".", ".", None, None, {}, {}, {}, {}, "stamp", "step.jsonl", None)


def module_of(case_id):
    """The module a collected case id names: drop the trailing class and method components.

    A class-level id must never masquerade as a module, so the prefix is derived per case with
    ``rsplit('.', 2)[0]`` rather than by splitting on the first dot. This keeps the parity assertion
    matching the real ``tests.sofa.test_promote`` module (C1).
    """
    return case_id.rsplit(".", 2)[0]


class InventoryCollectionParityTests(unittest.TestCase):
    def test_no_executed_suite_module_is_a_failed_placeholder_in_inventory_collection_context(self):
        ids = collector().test_inventory(ROOT)
        self.assertTrue(ids, "the collector discovered no cases at all")
        modules = {module_of(case_id) for case_id in ids}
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
        modules = {module_of(case_id) for case_id in ids}
        self.assertIn("tests.sofa.test_promote", modules)
        self.assertFalse(
            [case_id for case_id in ids if case_id.startswith("unittest.loader._FailedTest")],
            "inventory collection must not report executed modules as failed placeholders")


class InventoryInterpreterSelectionTests(unittest.TestCase):
    def test_collector_uses_path_python_not_controller_interpreter(self):
        captured = {}

        def fake_run(argv, **kwargs):
            captured["argv"] = argv
            return types.SimpleNamespace(returncode=0, stdout="tests.fake.Case.test_sentinel\n")

        with mock.patch.object(implement.shutil, "which", return_value="/toolchain/bin/python"), \
                mock.patch.object(implement.subprocess, "run", side_effect=fake_run):
            ids = collector().test_inventory(Path("."))
        self.assertEqual(captured["argv"][0], "/toolchain/bin/python")
        self.assertEqual(ids, ["tests.fake.Case.test_sentinel"])

    def test_collector_falls_back_to_current_interpreter_without_path_python(self):
        captured = {}

        def fake_run(argv, **kwargs):
            captured["argv"] = argv
            return types.SimpleNamespace(returncode=0, stdout="")

        with mock.patch.object(implement.shutil, "which", return_value=None), \
                mock.patch.object(implement.subprocess, "run", side_effect=fake_run):
            ids = collector().test_inventory(Path("."))
        self.assertEqual(captured["argv"][0], implement.sys.executable)
        self.assertEqual(ids, [])


if __name__ == "__main__":
    unittest.main()
