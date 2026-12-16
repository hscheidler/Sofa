"""Sensor: the verify-done context must carry a freshly collected inventory.

``Worker.context`` answered the verify-done step with ``impl["test_inventory"]``,
the snapshot recorded at protection time (src/sofa/implement.py:852). A done
criterion naming a case collected after that snapshot was then judged against a
stale list. This case pins the promised contract: the verify-done context equals
``Worker.test_inventory(tree)`` and the collection holds no loader placeholder.
"""

import subprocess
import shutil
import tempfile
import unittest
from pathlib import Path

from sofa.implement import Worker


class VerifyDoneFreshInventoryTests(unittest.TestCase):
    """context(task, m, "verify-done", tree) answers with a fresh collection."""

    @staticmethod
    def _git(root, *args):
        subprocess.run(["git", "-C", str(root), *args], check=True,
                       capture_output=True)

    def _fixture_tree(self):
        root = Path(tempfile.mkdtemp(prefix="inventory-fresh-"))
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        identity = ["-c", "user.name=sensor", "-c", "user.email=sensor@localhost"]
        self._git(root, "init", "-q")
        self._git(root, *identity, "commit", "--allow-empty", "-m", "base")
        tests = root / "tests"
        tests.mkdir()
        (tests / "__init__.py").write_text("", encoding="utf-8")
        (tests / "test_ok.py").write_text(
            "import unittest\n\n\nclass OkTests(unittest.TestCase):\n"
            "    def test_ok(self):\n        pass\n", encoding="utf-8")
        self._git(root, "add", "-A")
        self._git(root, *identity, "commit", "-m", "cases")
        return root

    def test_verify_done_context_answers_with_a_fresh_inventory(self):
        root = self._fixture_tree()
        worker = Worker.__new__(Worker)
        task = {"id": "sensor", "title": "sensor", "description": ""}
        ctx = Worker.context(worker, task, {"impl": {}}, "verify-done", root)
        fresh = Worker.test_inventory(worker, root)
        self.assertTrue(fresh, "fixture must collect at least one real case")
        self.assertFalse(
            any(row.startswith("unittest.loader._FailedTest.") for row in fresh),
            "every fixture module must import cleanly: " + repr(fresh))
        self.assertEqual(
            ctx["test_inventory"], fresh,
            "verify-done must answer with the freshly collected inventory, "
            "not the cached impl snapshot")