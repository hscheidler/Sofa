"""Guards for destructive push rejection, explicit-path commit safety and main preservation."""

import subprocess
import tempfile
import unittest
from pathlib import Path

from diwan import Refused
from sofa.git_guard import forbid_destructive_git
from sofa.implement import Worker
from sofa.promote import Promoter


def run_git(repo, *args, check=True):
    return subprocess.run(["git", "-C", str(repo), *args], check=check,
                          capture_output=True, text=True)


class PushGuardTests(unittest.TestCase):
    def test_force_aliases_and_plus_refspec_are_refused(self):
        for args in (
            ("push", "--force", "origin", "HEAD:refs/heads/sofa/task-x"),
            ("push", "-f", "origin", "HEAD:refs/heads/sofa/task-x"),
            ("push", "-uf", "origin", "HEAD:refs/heads/sofa/task-x"),
            ("push", "--force-with-lease", "origin", "HEAD:refs/heads/sofa/task-x"),
            ("push", "--force-if-includes", "origin", "HEAD:refs/heads/sofa/task-x"),
            ("push", "origin", "+HEAD:refs/heads/sofa/task-x"),
            ("-c", "x=y", "push", "--quiet", "origin", "+HEAD:refs/heads/sofa/task-x"),
        ):
            with self.subTest(args=args), self.assertRaises(Refused):
                forbid_destructive_git(args)

    def test_deletions_broad_pushes_and_main_are_refused(self):
        for args in (
            ("push", "--delete", "origin", "sofa/task-x"),
            ("push", "-d", "origin", "sofa/task-x"),
            ("push", "origin", ":refs/heads/sofa/task-x"),
            ("push", "--mirror", "origin"),
            ("push", "--all", "origin"),
            ("push", "--tags", "origin"),
            ("push", "--prune", "origin", "sofa/task-x"),
            ("push", "origin", "HEAD:refs/heads/main"),
            ("push", "origin", "main"),
            ("push", "origin", "HEAD:refs/heads/a", "HEAD:refs/heads/b"),
            ("push", "--unknown-option", "origin", "HEAD:refs/heads/sofa/task-x"),
        ):
            with self.subTest(args=args), self.assertRaises(Refused):
                forbid_destructive_git(args)

    def test_plain_task_branch_push_is_allowed(self):
        forbid_destructive_git(("-c", "core.sshCommand=ssh -F /dev/null", "push", "--quiet", "-u",
                                "origin", "HEAD:refs/heads/sofa/task-x"))
        forbid_destructive_git(("push", "origin", "sofa/task-x"))
        forbid_destructive_git(("push", "origin", "main"), allow_main=True)

    def test_worker_git_wrapper_uses_the_shared_guard(self):
        w = Worker.__new__(Worker)
        with self.assertRaises(Refused):
            w.git("/tmp", "push", "origin", "+HEAD:refs/heads/sofa/task-x")
        with self.assertRaises(Refused):
            w.git("/tmp", "push", "-uf", "origin", "HEAD:refs/heads/sofa/task-x")
        with self.assertRaises(Refused):
            w.git("/tmp", "push", "origin", "HEAD:refs/heads/main")


class CommitSafetyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name)
        run_git(self.repo, "init", "-q", "-b", "main")
        (self.repo / "src").mkdir()
        (self.repo / "src/a.py").write_text("a = 1\n", encoding="utf-8")
        (self.repo / "src/b.py").write_text("b = 1\n", encoding="utf-8")
        run_git(self.repo, "add", "-A")
        run_git(self.repo, "-c", "user.name=T", "-c", "user.email=t@e", "commit", "-qm", "base")
        self.w = Worker.__new__(Worker)

    def test_commit_stages_only_explicit_paths_and_leaves_stray_worktree_changes(self):
        run_git(self.repo, "checkout", "-qb", "sofa/task-x")
        (self.repo / "src/a.py").write_text("a = 2\n", encoding="utf-8")
        (self.repo / "src/b.py").write_text("b = 999\n", encoding="utf-8")
        (self.repo / "stray.txt").write_text("generated\n", encoding="utf-8")
        self.w.commit(str(self.repo), "feat: change a", paths=["src/a.py"])
        changed = run_git(self.repo, "diff-tree", "--no-commit-id", "--name-only", "-r", "HEAD").stdout.splitlines()
        self.assertEqual(changed, ["src/a.py"])
        status = run_git(self.repo, "status", "--porcelain").stdout
        self.assertIn("src/b.py", status)
        self.assertIn("stray.txt", status)

    def test_commit_requires_explicit_paths(self):
        with self.assertRaises(Refused):
            self.w.commit(str(self.repo), "feat: nothing explicit")

    def test_amend_is_refused_on_main(self):
        run_git(self.repo, "checkout", "-q", "main")
        (self.repo / "src/a.py").write_text("a = 2\n", encoding="utf-8")
        with self.assertRaises(Refused):
            self.w.commit(str(self.repo), "feat: amend main", amend=True, paths=["src/a.py"])

    def test_commit_refuses_a_deletion_of_an_existing_path(self):
        run_git(self.repo, "checkout", "-qb", "sofa/task-x")
        (self.repo / "src/a.py").unlink()
        with self.assertRaises(Refused):
            self.w.commit(str(self.repo), "feat: delete a", paths=["src/a.py"])


class WorktreeAdminLockTests(unittest.TestCase):
    def test_repo_and_linked_worktree_share_the_common_lock_file(self):
        from sofa.git_guard import _common_git_dir, worktree_admin_lock

        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            run_git(repo, "init", "-q", "-b", "main")
            (repo / "a.txt").write_text("a\n", encoding="utf-8")
            run_git(repo, "add", "-A")
            run_git(repo, "-c", "user.name=T", "-c", "user.email=t@e", "commit", "-qm", "base")
            linked = Path(tmp) / "linked"
            run_git(repo, "worktree", "add", "-q", "--detach", str(linked), "HEAD")
            self.assertEqual(_common_git_dir(linked), _common_git_dir(repo))
            with worktree_admin_lock(repo):
                pass
            self.assertTrue((repo / ".git" / "sofa-worktree-admin.lock").is_file())


class MainPreservationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name)
        run_git(self.repo, "init", "-q", "-b", "main")
        (self.repo / "main_only.py").write_text("MAIN = 1\n", encoding="utf-8")
        (self.repo / "shared.py").write_text("BASE = 1\n", encoding="utf-8")
        run_git(self.repo, "add", "-A")
        run_git(self.repo, "-c", "user.name=T", "-c", "user.email=t@e", "commit", "-qm", "base")
        self.base = run_git(self.repo, "rev-parse", "HEAD").stdout.strip()
        run_git(self.repo, "checkout", "-qb", "sofa/task-x")
        (self.repo / "task_only.py").write_text("TASK = 1\n", encoding="utf-8")
        run_git(self.repo, "add", "-A")
        run_git(self.repo, "-c", "user.name=T", "-c", "user.email=t@e", "commit", "-qm", "task")
        self.before = run_git(self.repo, "rev-parse", "HEAD").stdout.strip()
        run_git(self.repo, "checkout", "-q", "main")
        (self.repo / "main_only.py").write_text("MAIN = 2\n", encoding="utf-8")
        (self.repo / "new_main.py").write_text("NEW = 1\n", encoding="utf-8")
        run_git(self.repo, "add", "-A")
        run_git(self.repo, "-c", "user.name=T", "-c", "user.email=t@e", "commit", "-qm", "main moved")
        self.main = run_git(self.repo, "rev-parse", "HEAD").stdout.strip()
        run_git(self.repo, "update-ref", "refs/remotes/origin/main", self.main)
        run_git(self.repo, "checkout", "-q", "sofa/task-x")
        run_git(self.repo, "-c", "user.name=T", "-c", "user.email=t@e", "merge", "--no-edit", "origin/main")
        self.merged = run_git(self.repo, "rev-parse", "HEAD").stdout.strip()
        self.p = Promoter.__new__(Promoter)

    def test_clean_merge_preserves_main_changes(self):
        self.p.verify_main_preserved(str(self.repo), self.before, self.merged)

    def test_preservation_uses_one_tree_diff_instead_of_per_path_probes(self):
        calls = []
        original = self.p.git

        def record(tree, *args):
            calls.append(args)
            return original(tree, *args)

        self.p.git = record
        self.p.verify_main_preserved(str(self.repo), self.before, self.merged)
        diffs = [args for args in calls if args and args[0] == "diff"]
        self.assertEqual(len(diffs), 3)
        self.assertTrue(all("--" not in args for args in diffs))

    def test_merge_that_drops_a_main_only_change_is_refused(self):
        # Rewrite the merged tree to the old main_only.py content while keeping main as a parent.
        (self.repo / "main_only.py").write_text("MAIN = 1\n", encoding="utf-8")
        run_git(self.repo, "add", "main_only.py")
        run_git(self.repo, "-c", "user.name=T", "-c", "user.email=t@e", "commit", "--amend", "-qm", "bad merge")
        bad = run_git(self.repo, "rev-parse", "HEAD").stdout.strip()
        with self.assertRaises(Refused):
            self.p.verify_main_preserved(str(self.repo), self.before, bad)

    def test_resolution_paths_may_legitimately_differ_from_main(self):
        (self.repo / "main_only.py").write_text("MAIN = 9\n", encoding="utf-8")
        run_git(self.repo, "add", "main_only.py")
        run_git(self.repo, "-c", "user.name=T", "-c", "user.email=t@e", "commit", "--amend", "-qm", "resolved")
        resolved = run_git(self.repo, "rev-parse", "HEAD").stdout.strip()
        self.p.verify_main_preserved(str(self.repo), self.before, resolved, ["main_only.py"])


if __name__ == "__main__":
    unittest.main()
