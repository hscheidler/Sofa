"""Regression guards for store-snapshot merge conflicts and JSON-safe context."""

import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from diwan import Refused
from sofa.implement import Worker
from sofa.promote import Promoter


def _git(repo, *args, check=True):
    p = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
    if check and p.returncode:
        raise AssertionError((p.stdout + p.stderr).strip())
    return p.stdout.strip()


class CriteriaStalenessSerializationTests(unittest.TestCase):
    def test_staleness_head_is_a_json_string_for_a_path_tree(self):
        with tempfile.TemporaryDirectory() as tmp:
            worker = Worker.__new__(Worker)
            meta = {"done_criteria": [], "impl": {"last_check": {"checks": []}, "guards": []}}
            block = worker.criterion_staleness(Path(tmp), meta)
            self.assertEqual(block["head"], str(Path(tmp)))
            self.assertIn(str(Path(tmp)), json.dumps({"criterion_staleness": block}))


class StoreSnapshotConflictTests(unittest.TestCase):
    def test_integrate_main_resolves_store_only_conflict_to_main_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            origin, repo = root / "origin.git", root / "repo"
            _git(root, "init", "--bare", "--quiet", str(origin))
            _git(root, "init", "-q", "-b", "main", str(repo))
            _git(repo, "config", "user.name", "T")
            _git(repo, "config", "user.email", "t@e")
            _git(repo, "remote", "add", "origin", str(origin))
            (repo / ".sofa" / "history").mkdir(parents=True)
            (repo / "src").mkdir()
            (repo / ".sofa" / "history" / "x.jsonl").write_text("base\n", encoding="utf-8")
            (repo / "src" / "a.py").write_text("base\n", encoding="utf-8")
            _git(repo, "add", "-A")
            _git(repo, "commit", "-qm", "base")
            _git(repo, "push", "-q", "-u", "origin", "main")

            _git(repo, "checkout", "-qb", "sofa/task-x")
            (repo / ".sofa" / "history" / "x.jsonl").write_text("branch\n", encoding="utf-8")
            (repo / "src" / "a.py").write_text("branch code\n", encoding="utf-8")
            _git(repo, "add", "-A")
            _git(repo, "commit", "-qm", "task")

            _git(repo, "checkout", "-q", "main")
            (repo / ".sofa" / "history" / "x.jsonl").write_text("main\n", encoding="utf-8")
            _git(repo, "add", "-A")
            _git(repo, "commit", "-qm", "main store")
            _git(repo, "push", "-q", "origin", "main")
            _git(repo, "checkout", "-q", "sofa/task-x")

            def git(cwd, *args):
                p = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True)
                if p.returncode:
                    raise Refused((p.stderr or p.stdout).strip())
                return p.stdout.strip()

            promoter = Promoter.__new__(Promoter)
            promoter.git = git
            changed, conflicts = promoter.integrate_main(repo)
            self.assertTrue(changed)
            self.assertEqual(conflicts, [])
            self.assertEqual((repo / ".sofa" / "history" / "x.jsonl").read_text(encoding="utf-8"), "main\n")
            self.assertEqual((repo / "src" / "a.py").read_text(encoding="utf-8"), "branch code\n")


if __name__ == "__main__":
    unittest.main()
