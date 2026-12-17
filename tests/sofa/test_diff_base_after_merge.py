"""A branch that merged main must be diffed against the merged upstream tip, not the old base.

Regression: ``sofa-876882f2``'s branch merged ``origin/main`` (83 commits). ``impl["base"]`` stayed the original
commit, so ``git diff base..head`` was 6 MB: the implement context exceeded the step's token reservation and every
implement attempt was refused ("request exceeds step reservation or model cap"), while adversarial-review prompts
carried all of main's changes and timed out. The change diff - implement context, review context and diffstat -
is now taken against the newest upstream tip merged into the branch (``diff_base``); a branch that never merged
main still diffs from its recorded base.
"""

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from sofa.implement import Worker

OP = dict(model="m", verifier_model="v", output=1024, input_usd_per_token=5e-8, output_usd_per_token=3e-7,
          verifier_input_usd_per_token=4e-8, verifier_output_usd_per_token=8e-8, owner="vscode", timeout=600)


def worker():
    return Worker(".", ".", None, None, OP, {}, {}, {}, "stamp", "step.jsonl", None)


def run_git(repo, *args):
    p = subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@invalid", *args],
                       capture_output=True, text=True)
    if p.returncode:
        raise AssertionError("git %s failed: %s" % (args, p.stderr))
    return p.stdout.strip()


class RebasedBranchTests(unittest.TestCase):
    """A branch recreated/restacked on a newer main has no merge commit; its own diff must still exclude main."""

    def setUp(self):
        self.repo = Path(tempfile.mkdtemp(prefix="sofa-diff-base-rebased-"))
        self.addCleanup(shutil.rmtree, self.repo, True)
        run_git(self.repo, "init", "-q", "-b", "main")
        (self.repo / "main.py").write_text("main = 1\n")
        run_git(self.repo, "add", "-A")
        run_git(self.repo, "commit", "-qm", "old base")
        self.base = run_git(self.repo, "rev-parse", "HEAD")
        run_git(self.repo, "checkout", "-qb", "feature")
        (self.repo / "upstream.py").write_text("upstream = 2\n")
        run_git(self.repo, "add", "-A")
        run_git(self.repo, "commit", "-qm", "feature change")
        run_git(self.repo, "checkout", "-q", "main")
        run_git(self.repo, "merge", "--no-ff", "--no-edit", "-q", "feature")
        self.upstream = run_git(self.repo, "rev-parse", "HEAD")
        run_git(self.repo, "update-ref", "refs/remotes/origin/main", self.upstream)
        run_git(self.repo, "checkout", "-qb", "task")
        (self.repo / "task.py").write_text("task = 1\n")
        run_git(self.repo, "add", "-A")
        run_git(self.repo, "commit", "-qm", "task change")
        self.head = run_git(self.repo, "rev-parse", "HEAD")

    def test_linear_branch_on_newer_main_excludes_upstream_commits(self):
        w = worker()
        self.assertEqual(w.merged_upstream(self.repo, self.base, self.head), self.upstream)
        self.assertEqual(w.diff_base(self.repo, self.base, self.head), self.upstream)
        diff = w.git(self.repo, "diff", w.diff_base(self.repo, self.base, self.head), self.head)
        self.assertIn("task.py", diff)
        self.assertNotIn("upstream.py", diff)
        self.assertNotIn("main.py", diff)


class LocalStoreCommitBaseTests(unittest.TestCase):
    """A task base that is a local store-only commit not on origin/main must not become a huge pseudo-diff."""

    def setUp(self):
        self.repo = Path(tempfile.mkdtemp(prefix="sofa-diff-base-store-"))
        self.addCleanup(shutil.rmtree, self.repo, True)
        run_git(self.repo, "init", "-q", "-b", "main")
        (self.repo / "main.py").write_text("main = 1\n")
        run_git(self.repo, "add", "-A")
        run_git(self.repo, "commit", "-qm", "initial")
        initial = run_git(self.repo, "rev-parse", "HEAD")
        # The live main carries a local-only store snapshot commit that origin/main never received.
        (self.repo / ".sofa" / "issues").mkdir(parents=True)
        (self.repo / ".sofa" / "issues" / "one.md").write_text("store snapshot\n")
        run_git(self.repo, "add", "-A")
        run_git(self.repo, "commit", "-qm", "Save the live work-item store")
        self.base = run_git(self.repo, "rev-parse", "HEAD")
        # origin/main advanced independently from the shared initial commit.
        run_git(self.repo, "checkout", "-q", "-b", "remote", initial)
        (self.repo / "upstream.py").write_text("upstream = 2\n")
        run_git(self.repo, "add", "-A")
        run_git(self.repo, "commit", "-qm", "upstream moved")
        self.upstream = run_git(self.repo, "rev-parse", "HEAD")
        run_git(self.repo, "update-ref", "refs/remotes/origin/main", self.upstream)
        # The task branch starts from the local store commit and has no change of its own yet.
        run_git(self.repo, "checkout", "-q", "-b", "task", self.base)
        self.head = self.base

    def test_older_merge_base_is_not_treated_as_merged_upstream(self):
        w = worker()
        self.assertIsNone(w.merged_upstream(self.repo, self.base, self.head))
        self.assertEqual(w.diff_base(self.repo, self.base, self.head), self.base)
        self.assertEqual(w.git(self.repo, "diff", w.diff_base(self.repo, self.base, self.head), self.head), "")

    def test_branch_change_diff_excludes_store_snapshot_and_upstream(self):
        w = worker()
        (self.repo / "task.py").write_text("task = 1\n")
        run_git(self.repo, "add", "-A")
        run_git(self.repo, "commit", "-qm", "task change")
        head = run_git(self.repo, "rev-parse", "HEAD")
        diff = w.git(self.repo, "diff", w.diff_base(self.repo, self.base, head), head)
        self.assertIn("task.py", diff)
        self.assertNotIn(".sofa/issues/one.md", diff)
        self.assertNotIn("upstream.py", diff)

    def test_after_merging_origin_main_the_merged_tip_is_the_base(self):
        w = worker()
        run_git(self.repo, "merge", "--no-edit", "-q", self.upstream)
        head = run_git(self.repo, "rev-parse", "HEAD")
        self.assertEqual(w.merged_upstream(self.repo, self.base, head), self.upstream)
        diff = w.git(self.repo, "diff", w.diff_base(self.repo, self.base, head), head)
        self.assertNotIn("upstream.py", diff)


class DiffBaseAfterMergeTests(unittest.TestCase):
    def setUp(self):
        self.repo = Path(tempfile.mkdtemp(prefix="sofa-diff-base-"))
        self.addCleanup(shutil.rmtree, self.repo, True)
        run_git(self.repo, "init", "-q", "-b", "main")
        (self.repo / "main.py").write_text("main = 1\n")
        (self.repo / "tests").mkdir()
        (self.repo / "tests" / "test_main.py").write_text("main_test = 1\n")
        run_git(self.repo, "add", "-A")
        run_git(self.repo, "commit", "-qm", "base")
        self.base = run_git(self.repo, "rev-parse", "HEAD")

        run_git(self.repo, "checkout", "-qb", "task")
        (self.repo / "task.py").write_text("task = 1\n")
        (self.repo / "tests" / "test_task.py").write_text("task_test = 1\n")
        run_git(self.repo, "add", "-A")
        run_git(self.repo, "commit", "-qm", "task change")
        self.task_head = run_git(self.repo, "rev-parse", "HEAD")

        run_git(self.repo, "checkout", "-q", "main")
        (self.repo / "upstream.py").write_text("upstream = 2\n")
        (self.repo / "tests" / "test_main.py").write_text("main_test = 2\n")
        run_git(self.repo, "add", "-A")
        run_git(self.repo, "commit", "-qm", "main moved")
        self.upstream = run_git(self.repo, "rev-parse", "HEAD")

        run_git(self.repo, "checkout", "-q", "task")
        run_git(self.repo, "merge", "--no-edit", "-q", "main")
        self.head = run_git(self.repo, "rev-parse", "HEAD")

    def test_merged_upstream_is_the_main_tip(self):
        self.assertEqual(worker().merged_upstream(self.repo, self.base, self.head), self.upstream)

    def test_diff_base_is_the_merged_upstream_tip(self):
        self.assertEqual(worker().diff_base(self.repo, self.base, self.head), self.upstream)

    def test_the_change_diff_excludes_upstream_commits(self):
        w = worker()
        diff = w.git(self.repo, "diff", w.diff_base(self.repo, self.base, self.head), self.head)
        self.assertIn("task.py", diff)
        self.assertNotIn("upstream.py", diff)
        self.assertNotIn("main.py", diff)

    def test_a_branch_without_a_merge_keeps_its_recorded_base(self):
        w = worker()
        self.assertIsNone(w.merged_upstream(self.repo, self.base, self.task_head))
        self.assertEqual(w.diff_base(self.repo, self.base, self.task_head), self.base)

    def test_changed_test_modules_ignores_main_test_changes(self):
        changed = worker().changed_test_modules(self.repo, self.base)
        self.assertIn("test_task", changed)
        self.assertNotIn("test_main", changed)

    def test_the_implement_context_diff_excludes_upstream_commits(self):
        w = worker()
        task = {"id": "sofa-1", "title": "t", "description": "d", "metadata": {"sofa": {}}}
        sofa = {"impl": {"base": self.base, "tree": str(self.repo)}, "done_criteria": [], "touchpoints": []}
        ctx = w.context(task, sofa, "implement", self.repo)
        self.assertIn("task.py", ctx["diff"])
        self.assertNotIn("upstream.py", ctx["diff"])
        self.assertNotIn("main.py", ctx["diff"])


if __name__ == "__main__":
    unittest.main()
