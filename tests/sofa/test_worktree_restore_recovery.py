"""Recovery guard: reopening a task whose worktree and local branch were removed by cleanup.

The pushed task branch (remote-tracking ref) or its recorded head must be restored, not a fresh
branch from the repository's current HEAD. Otherwise the recorded base..head diff spans all of main
since the old base and the next model prompt exceeds the step reservation.
"""

import json
import subprocess
import tempfile
import unittest
from functools import partial
from pathlib import Path

from sofa.activity import record
from sofa.implement import Worker


class WorktreeRestoreRecovery(unittest.TestCase):
    def _g(self, repo, *args):
        subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True)

    def test_removed_worktree_and_branch_restore_the_pushed_task_head(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo, state = root / "repo", root / "state"
            repo.mkdir()
            self._g(repo, "init", "-q", "-b", "main")
            self._g(repo, "config", "user.email", "t@example.invalid")
            self._g(repo, "config", "user.name", "t")
            (repo / "main.py").write_text("base = 1\n", encoding="utf-8")
            self._g(repo, "add", "-A")
            self._g(repo, "commit", "-qm", "base")
            base = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()

            branch = "sofa/task-sofa-1"
            self._g(repo, "checkout", "-qb", branch)
            (repo / "task.py").write_text("task = 1\n", encoding="utf-8")
            self._g(repo, "add", "-A")
            self._g(repo, "commit", "-qm", "task")
            task_head = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()

            # Simulate the pushed remote-tracking branch, then cleanup removing the local branch and tree.
            self._g(repo, "update-ref", "refs/remotes/origin/" + branch, task_head)
            self._g(repo, "checkout", "-q", "main")
            self._g(repo, "branch", "-D", branch)
            (repo / "upstream.py").write_text("upstream = 2\n", encoding="utf-8")
            self._g(repo, "add", "-A")
            self._g(repo, "commit", "-qm", "main moved")
            tree = state / "work" / "sofa-1"

            w = Worker(repo, state, None, None, {}, {}, {}, {}, "stamp", state / "step.log", lambda *a, **k: None)
            task = {"id": "sofa-1", "title": "t", "description": "d"}
            m = {"impl": {"base": base, "head": task_head, "branch": branch, "tree": str(tree)}}
            w.ensure_worktree(task, m)
            self.assertEqual(m["impl"]["base"], base)
            self.assertEqual(m["impl"]["head"], task_head)
            self.assertTrue((tree / "task.py").is_file())
            self.assertFalse((tree / "upstream.py").exists())

    def test_unrecorded_stale_tree_on_main_is_quarantined_and_rebuilt_at_task_head(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo, state = root / "repo", root / "state"
            repo.mkdir()
            self._g(repo, "init", "-q", "-b", "main")
            self._g(repo, "config", "user.email", "t@example.invalid")
            self._g(repo, "config", "user.name", "t")
            (repo / "main.py").write_text("base = 1\n", encoding="utf-8")
            self._g(repo, "add", "-A")
            self._g(repo, "commit", "-qm", "base")
            base = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()
            self._g(repo, "checkout", "-qb", "sofa/task-sofa-1")
            (repo / "task.py").write_text("task = 1\n", encoding="utf-8")
            self._g(repo, "add", "-A")
            self._g(repo, "commit", "-qm", "task")
            task_head = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()
            self._g(repo, "checkout", "-q", "main")
            (repo / "upstream.py").write_text("upstream = 2\n", encoding="utf-8")
            self._g(repo, "add", "-A")
            self._g(repo, "commit", "-qm", "main moved")
            main_tip = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()
            # Simulate an older recovery: local branch and unrecorded tree were recreated from main after cleanup.
            tree = state / "work" / "sofa-1"
            self._g(repo, "branch", "-f", "sofa/task-sofa-1", main_tip)
            self._g(repo, "worktree", "add", "--quiet", str(tree), "sofa/task-sofa-1")
            step_log = state / "step.log"
            w = Worker(repo, state, None, None, {}, {}, {}, {}, "stamp", step_log, partial(record, step_log))
            task = {"id": "sofa-1", "title": "t", "description": "d"}
            m = {"impl": {"base": base, "head": task_head, "branch": "sofa/task-sofa-1", "tree": None}}
            w.ensure_worktree(task, m)
            self.assertEqual(m["impl"]["head"], task_head)
            self.assertEqual(m["impl"]["base"], base)
            self.assertTrue((tree / "task.py").is_file())
            self.assertFalse((tree / "upstream.py").exists())
            self.assertEqual(len(list((state / "work").glob("sofa-1.broken-*"))), 1)
            events = [json.loads(line) for line in step_log.read_text(encoding="utf-8").splitlines()]
            self.assertTrue(any(e.get("event") == "implement.worktree_quarantined" and e.get("path")
                                for e in events))

    def test_an_adopted_unrecorded_fresh_tree_is_not_quarantined(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo, state = root / "repo", root / "state"
            repo.mkdir()
            self._g(repo, "init", "-q", "-b", "main")
            self._g(repo, "config", "user.email", "t@example.invalid")
            self._g(repo, "config", "user.name", "t")
            (repo / "main.py").write_text("base = 1\n", encoding="utf-8")
            self._g(repo, "add", "-A")
            self._g(repo, "commit", "-qm", "base")
            tree = state / "work" / "sofa-1"
            self._g(repo, "worktree", "add", "-q", "-b", "sofa/task-sofa-1", str(tree))
            w = Worker(repo, state, None, None, {}, {}, {}, {}, "stamp", state / "step.log", lambda *a, **k: None)
            task = {"id": "sofa-1", "title": "t", "description": "d"}
            m = {"impl": {}}
            w.ensure_worktree(task, m)
            self.assertTrue(tree.is_dir())
            self.assertEqual(list((state / "work").glob("sofa-1.broken-*")), [])


if __name__ == "__main__":
    unittest.main()
