"""Launch reports a reconcile fault that genuinely raises, and never propagates it.

reconcile_at_launch turns a raising sweep into one ``Reconcile: failed:`` message
so a broken store cannot abort startup. Earlier coverage exercised that branch only
through a corrupt-state scenario that now returns a named finding instead, so this
case drives a real exception through the seam to keep the branch executed.
"""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from sofa import controller
from sofa.storage import Store


class LaunchReconcileFailurePath(unittest.TestCase):
    def test_a_raising_reconcile_is_reported_once_and_never_raises(self):
        with tempfile.TemporaryDirectory() as root:
            repo = Path(root).resolve()
            Store(repo).create(title="planted", description="body", issue_type="task")
            messages = []
            with mock.patch("ottoman.store.Tracker.reconcile", side_effect=RuntimeError("boom")):
                controller.reconcile_at_launch(repo, messages.append)
            self.assertEqual(len(messages), 1, messages)
            self.assertTrue(messages[0].startswith("Reconcile: failed:"), messages)
            self.assertIn("boom", messages[0])


if __name__ == "__main__":
    unittest.main()
