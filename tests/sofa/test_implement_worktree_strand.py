"""Regression sensor for the stranded task worktree (sofa-3978570ad48b97a6dc65823edf08ee46).

A task worktree whose ``.git`` link is gone (an external ``git worktree prune``
deletes the admin dir but leaves the directory) must not strand the task: the
second ``ensure_worktree`` call quarantines the broken directory aside - renamed,
never deleted, with every uncommitted file kept - rebuilds a usable worktree on
the task branch, and logs ``implement.worktree_quarantined`` with the issue id
and the quarantine path. Before the fix the second call raised ``Refused`` and
the task could never be claimed again.

Protected sensor: the implementation step may not edit this file. Falsified by
reverting the quarantine fallback (second call refuses), by deleting the broken
tree instead of renaming it aside (uncommitted work lost), or by dropping the
quarantine log event (silent recovery).
"""

import subprocess
import tempfile
import unittest
from pathlib import Path

from sofa.implement import Worker


class EnsureWorktreeMissingLinkTest(unittest.TestCase):
    """One Worker, one temp repo: create the worktree, cut its .git link, recover."""

    def test_missing_link_tree_is_quarantined_and_recreated(self):
        events = []

        def log(event, **fields):
            events.append((event, fields))

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "repo"
            repo.mkdir()

            def git(*args, cwd=None):
                subprocess.run(["git", "-C", str(cwd if cwd is not None else repo), *args],
                               check=True, capture_output=True, text=True)

            git("init", "-q")
            git("symbolic-ref", "HEAD", "refs/heads/main")
            git("config", "user.email", "test@example.com")
            git("config", "user.name", "Sensor Test")
            (repo / "README").write_text("base\n", encoding="utf-8")
            git("add", "README")
            git("commit", "-q", "-m", "base")
            state = root / "state"
            state.mkdir()
            worker = Worker(repo, state, None, None, {}, {}, {}, {}, "quarantine-stamp",
                            state / "step.log", log)
            task = {"id": "sensor-test", "title": "sensor", "description": "sensor"}
            m = {}
            tree = worker.ensure_worktree(task, m)
            self.assertTrue(tree.is_dir())
            self.assertEqual(m["impl"]["branch"], "sofa/task-sensor-test")
            self.assertEqual(Path(m["impl"]["tree"]), tree)
            # The link is cut while uncommitted work appears in the tree.
            (tree / ".git").unlink()
            (tree / "keep.txt").write_text("uncommitted work\n", encoding="utf-8")
            # Second call recovers instead of refusing.
            recovered = worker.ensure_worktree(task, m)
            self.assertTrue(recovered.is_dir())
            head = subprocess.run(["git", "-C", str(recovered), "rev-parse", "HEAD"],
                                  capture_output=True, text=True)
            self.assertEqual(head.returncode, 0, head.stderr)
            broken = sorted((state / "work").glob("sensor-test.broken-*"))
            self.assertEqual([p.name for p in broken], ["sensor-test.broken-quarantine-stamp"])
            self.assertEqual((broken[0] / "keep.txt").read_text(encoding="utf-8"),
                             "uncommitted work\n")
            logged = [fields for event, fields in events if event == "implement.worktree_quarantined"]
            self.assertEqual(len(logged), 1)
            self.assertEqual(logged[0]["issue"], "sensor-test")
            self.assertEqual(logged[0]["path"], str(broken[0]))
            self.assertIn("no git link", logged[0]["reason"])


if __name__ == "__main__":
    unittest.main()
