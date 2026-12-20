"""Regression sensors for guards-mode widening to declared guard paths (sofa-66b7214f874ec5881e74fb02ee37420e).

Red until the change lands: the five cases assert the promised contracts — commit_edits
repairs a declared existing tests/ path, refuses an undeclared one, still admits a
brand-new tests/ file, builtin_sensor matches the tests/ tree, and guard_repair_paths
admits only tests/ paths — and go red again if the widening is dropped or over-widened.
"""

import subprocess
import tempfile
import unittest
from pathlib import Path

from diwan import Refused


def _repo_with_test(path, body):
    """A committed temp git tree holding one test file; returns (tmp, tree, head)."""
    tmp = tempfile.TemporaryDirectory()
    tree = Path(tmp.name)
    fp = tree / path
    fp.parent.mkdir(parents=True, exist_ok=True)
    fp.write_text(body, encoding="utf-8")
    for args in (["git", "init", "-q"],
                 ["git", "add", "-A"],
                 ["git", "-c", "user.name=t", "-c", "user.email=t", "commit", "-qm", "base"]):
        subprocess.run(args, cwd=str(tree), check=True, capture_output=True)
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(tree), check=True,
                          capture_output=True, text=True).stdout.strip()
    return tmp, tree, head


class DeclaredGuardPathTests(unittest.TestCase):
    def test_builtin_sensor_accepts_the_tests_tree(self):
        from sofa.delivery import builtin_sensor

        self.assertTrue(builtin_sensor("tests/sofa/test_x.py"))
        self.assertFalse(builtin_sensor("src/sofa/delivery.py"))

    def test_guards_mode_repairs_a_declared_existing_test(self):
        from sofa.delivery import commit_edits

        tmp, tree, head = _repo_with_test("tests/sofa/test_declared_guard.py", "declared\n")
        with tmp:
            rev = commit_edits(
                tree, head,
                [{"path": "tests/sofa/test_declared_guard.py", "old": "declared\n", "new": "repaired\n"}],
                (), guards=True, guard_paths={"tests/sofa/test_declared_guard.py"})
            blob = subprocess.run(["git", "show", rev + ":tests/sofa/test_declared_guard.py"],
                                  cwd=str(tree), check=True, capture_output=True, text=True).stdout
            self.assertEqual(blob, "repaired\n")

    def test_guards_mode_still_refuses_an_undeclared_existing_test(self):
        from sofa.delivery import commit_edits

        tmp, tree, head = _repo_with_test("tests/test_a.py", "DECLARED = 1\n")
        with tmp:
            with self.assertRaises(Refused) as caught:
                commit_edits(
                    tree, head,
                    [{"path": "tests/test_a.py", "old": "DECLARED = 1", "new": "CHANGED = 3"}],
                    (), guards=True, guard_paths=())
            # The refusal states both allowances now: adding new tests, and repairing a declared guard path.
            self.assertIn("protection may only add new tests or repair a declared guard path",
                          str(caught.exception))

    def test_guards_mode_still_admits_a_brand_new_test_file(self):
        from sofa.delivery import commit_edits

        tmp, tree, head = _repo_with_test("tests/test_a.py", "DECLARED = 1\n")
        with tmp:
            rev = commit_edits(
                tree, head, [{"path": "tests/test_new.py", "old": "", "new": "NEW = 1\n"}],
                (), guards=True, guard_paths=())
            blob = subprocess.run(["git", "show", rev + ":tests/test_new.py"], cwd=str(tree),
                                  check=True, capture_output=True, text=True).stdout
            self.assertEqual(blob, "NEW = 1\n")

    def test_guard_repair_paths_keeps_only_tests_paths(self):
        from sofa.delivery import guard_repair_paths

        guards = [{"path": "tests/a.py"}, {"path": "src/sofa/delivery.py"}, {"path": "docs/x.md"}]
        self.assertEqual(guard_repair_paths(guards), {"tests/a.py"})


if __name__ == "__main__":
    unittest.main()
