"""Regression guard for review-packet sources (criterion C5).

A review packet must carry, for every diff-touched src path, the source at
head and the base-revision text, resolved from the pinned revisions via
sofa.delivery.files_at plus ``git cat-file blob`` -- never by reading a
checked-out worktree. This suite pins that retrieval pair so a broken
revision walk or blob lookup fails here instead of shipping wrong bodies.
"""

import subprocess
import tempfile
import unittest
from pathlib import Path

from sofa.delivery import files_at

BASE_BODY = "VALUE = 1\n"
HEAD_BODY = "VALUE = 2\n"
TOUCHED = "src/sofa/x.py"


class DeliverySourceGuard(unittest.TestCase):
    def test_base_and_head_body_of_a_diff_touched_src_file_are_retrievable(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)

            def git(*args):
                return subprocess.check_output(["git", "-C", str(repo), *args])

            def body_at(revision):
                blob = files_at(repo, revision)[TOUCHED][1]
                return git("cat-file", "blob", blob).decode()

            git("init", "-q")
            git("config", "user.name", "Guard")
            git("config", "user.email", "guard@localhost")
            (repo / "src" / "sofa").mkdir(parents=True)
            (repo / TOUCHED).write_text(BASE_BODY)
            git("add", "-A")
            git("commit", "-q", "-m", "base")
            base = git("rev-parse", "HEAD").decode().strip()
            (repo / TOUCHED).write_text(HEAD_BODY)
            git("commit", "-q", "-a", "-m", "head")
            head = git("rev-parse", "HEAD").decode().strip()

            self.assertIn(TOUCHED, files_at(repo, head))
            self.assertEqual(body_at(head), HEAD_BODY)
            self.assertEqual(body_at(base), BASE_BODY)
            base_blob = files_at(repo, base)[TOUCHED][1]
            head_blob = files_at(repo, head)[TOUCHED][1]
            self.assertNotEqual(base_blob, head_blob)
