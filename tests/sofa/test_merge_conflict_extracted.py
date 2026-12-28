"""Merge conflict resolver includes branch-extracted modules related to a conflicted file."""

import tempfile
import unittest
from pathlib import Path

from sofa.promote import Promoter


class ConflictRelatedPathsTests(unittest.TestCase):
    def test_imported_branch_changed_modules_are_editable_related_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            pkg = tree / "src" / "sofa"
            pkg.mkdir(parents=True)
            (pkg / "runner.py").write_text(
                "from .runner_prompt import prompt\n"
                "from .runner_answers import answer\n",
                encoding="utf-8")
            (pkg / "runner_prompt.py").write_text("prompt = 1\n", encoding="utf-8")
            (pkg / "runner_answers.py").write_text("answer = 2\n", encoding="utf-8")
            (pkg / "unrelated.py").write_text("unrelated = 3\n", encoding="utf-8")
            promoter = Promoter.__new__(Promoter)
            promoter.git = lambda tree, *args: (
                "src/sofa/runner.py\nsrc/sofa/runner_prompt.py\n"
                "src/sofa/runner_answers.py\nsrc/sofa/unrelated.py\n"
                if args[:2] == ("diff", "--name-only") else "")
            promoter._conflict_text = lambda tree, rev, path: (
                (Path(tree) / path).read_text(encoding="utf-8"))

            related = promoter.conflict_related_paths(
                str(tree), "BASE", "OURS", ["src/sofa/runner.py"])

        self.assertEqual(set(related),
                         {"src/sofa/runner_prompt.py", "src/sofa/runner_answers.py"})
        self.assertNotIn("src/sofa/unrelated.py", related)


if __name__ == "__main__":
    unittest.main()
