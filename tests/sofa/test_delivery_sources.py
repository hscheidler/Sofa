"""Regression guard for review-packet sources (criterion C5).

A review packet must carry, for every diff-touched src path, the source at
head and the base-revision text, resolved from the pinned revisions via
sofa.delivery.files_at plus ``git cat-file blob`` -- never by reading a
checked-out worktree. This suite pins that retrieval pair so a broken
revision walk or blob lookup fails here instead of shipping wrong bodies.
"""

import inspect
import subprocess
import tempfile
import unittest
from pathlib import Path

from sofa.delivery import Delivery, files_at, source_bodies

BASE_BODY = "VALUE = 1\n"
HEAD_BODY = "VALUE = 2\n"
TOUCHED = "src/sofa/x.py"
ADDED = "src/sofa/new.py"


def repository(root, base_body, head_body):
    """Two commits on ``root`` so the touched file differs between base and head."""

    def git(*args):
        return subprocess.check_output(["git", "-C", str(root), *args]).decode()

    git("init", "-q")
    git("config", "user.name", "Guard")
    git("config", "user.email", "guard@localhost")
    (root / "src" / "sofa").mkdir(parents=True)
    (root / TOUCHED).write_text(base_body)
    git("add", "-A")
    git("commit", "-q", "-m", "base")
    base = git("rev-parse", "HEAD").strip()
    (root / TOUCHED).write_text(head_body)
    git("commit", "-q", "-a", "-m", "head")
    return base, git("rev-parse", "HEAD").strip()


class DeliverySourceGuard(unittest.TestCase):
    def test_base_body_is_read_from_the_pinned_base_commit(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            base, head = repository(repo, BASE_BODY, HEAD_BODY)

            self.assertIn(TOUCHED, files_at(repo, head))
            self.assertNotEqual(files_at(repo, base)[TOUCHED][1], files_at(repo, head)[TOUCHED][1])
            self.assertEqual(source_bodies(repo, head, [TOUCHED])[TOUCHED], HEAD_BODY)
            self.assertEqual(source_bodies(repo, base, [TOUCHED])[TOUCHED], BASE_BODY)

    def test_a_path_absent_from_the_revision_has_no_body(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            base, _ = repository(repo, BASE_BODY, HEAD_BODY)

            bodies = source_bodies(repo, base, [TOUCHED, ADDED])
            self.assertEqual(set(bodies), {TOUCHED})

    def test_base_and_head_body_of_a_diff_touched_src_file_are_retrievable(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            base, head = repository(repo, BASE_BODY, HEAD_BODY)

            # TOUCHED is nested, so it resolves only when files_at walks the tree
            # recursively (`ls-tree -r`). Dropping that flag must fail this case:
            # that is what makes it a discriminating sensor for the guard.
            self.assertIn(TOUCHED, files_at(repo, base))
            self.assertIn(TOUCHED, files_at(repo, head))
            self.assertEqual(source_bodies(repo, base, [TOUCHED])[TOUCHED], BASE_BODY)
            self.assertEqual(source_bodies(repo, head, [TOUCHED])[TOUCHED], HEAD_BODY)

    def test_packet_asks_the_base_revision_for_diff_touched_bodies(self):
        packet = inspect.getsource(Delivery._advance)
        self.assertIn('context["base_sources"] = source_bodies(tree, d["base"], touched_src)', packet)
