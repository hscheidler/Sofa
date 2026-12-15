"""Guards for the self-deploy core (sofa-130c3bbd63d2e198fe2ad68f85e32e7c, criterion C1).

Before ``sofa.deploy`` exists the case still collects and passes: it pins the
reused primitives the design promises - one canonical state directory per
project (src/sofa/project_config.py:41) and the atomic ``write_json``
(src/sofa/project_config.py:145). Once the module imports, the same case
additionally runs the documented pending contract: ``pending()`` is 0 for a
``.sofa``-only commit, 1 for a ``src/`` commit, also counts deployable
``tests/`` commits, and reports at least 1 pending when the installed
revision is absent (bootstrap).
"""

import json
import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

try:
    from sofa import deploy
except ImportError:  # pre-implementation: only the reused-primitive legs run
    deploy = None

from sofa import project_config


def git(repo, *args):
    run = subprocess.run(("git", "-C", str(repo), *args), check=True,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return run.stdout.decode()


def commit_all(repo, message):
    git(repo, "add", "-A")
    git(repo, "-c", "user.email=guard@example.com", "-c", "user.name=guard",
        "commit", "-m", message)
    return git(repo, "rev-parse", "HEAD").strip()


class PendingTests(unittest.TestCase):
    def test_pending_counts_only_deployable_commits(self):
        """C1: pending() counts only deployable commits since the installed
        revision, and bootstraps when the installed revision is absent."""
        # state_dir keys one directory per project: two spellings of the same
        # repo path must agree (src/sofa/project_config.py:38-41).
        with tempfile.TemporaryDirectory() as tmp:
            # One project, one state directory: a second spelling of the same
            # path must key the same directory (src/sofa/project_config.py:38-41).
            # The parent spelling is deliberately not compared: in the sandbox the
            # state base itself may live under the temp parent, which state_dir
            # refuses as inside-the-project (it raised in the last round).
            self.assertEqual(project_config.state_dir(tmp),
                             project_config.state_dir(tmp + os.sep))
            self.assertEqual(project_config.state_dir(tmp),
                             project_config.state_dir(os.path.join(tmp, ".")))
            self.assertTrue(Path(project_config.state_dir(tmp)).is_absolute())
        # write_json lands its payload complete and atomic, with no temp
        # sibling left behind (src/sofa/project_config.py:145).
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "deploy.json"
            project_config.write_json(target, {"revision": "r1"})
            self.assertEqual(json.loads(target.read_text()), {"revision": "r1"})
            self.assertEqual(sorted(os.listdir(tmp)), ["deploy.json"])

        if deploy is None:
            # `sofa.deploy` is the change under protection; the assertions
            # above are the part of this guard reachable before it exists.
            return

        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            git(repo, "init", "-q")
            (repo / "src").mkdir()
            (repo / "src" / "keep.txt").write_text("x\n")
            base = commit_all(repo, "base")
            original = deploy.installed_revision

            def installed(*args, **kwargs):
                return base

            def absent(*args, **kwargs):
                return None

            try:
                deploy.installed_revision = installed
                # Installed exactly at HEAD: nothing pending.
                self.assertEqual(deploy.pending(str(repo)), 0)
                # A .sofa-only commit is not deployable.
                (repo / ".sofa").mkdir()
                (repo / ".sofa" / "ledger.db").write_bytes(b"x")
                commit_all(repo, "state only")
                self.assertEqual(deploy.pending(str(repo)), 0,
                                 "a .sofa-only commit must not count as pending")
                # A src/ commit is exactly one pending commit.
                (repo / "src" / "keep.txt").write_text("y\n")
                commit_all(repo, "code change")
                self.assertEqual(deploy.pending(str(repo)), 1,
                                 "exactly the src/ commit counts as pending")
                # tests/ is deployable too.
                (repo / "tests").mkdir()
                (repo / "tests" / "note.txt").write_text("n\n")
                commit_all(repo, "test change")
                self.assertEqual(deploy.pending(str(repo)), 2)
                # Absent installed revision: bootstrap, at least one pending.
                deploy.installed_revision = absent
                self.assertGreaterEqual(deploy.pending(str(repo)), 1,
                                        "an unknown revision must bootstrap")
            finally:
                deploy.installed_revision = original

        # write_state/read_state meet at state_dir(repo)/deploy.json, private
        # at mode 600, through the atomic writer.
        with tempfile.TemporaryDirectory() as tmp:
            state = {"revision": "abc"}
            deploy.write_state(tmp, state)
            path = Path(project_config.state_dir(tmp)) / "deploy.json"
            self.assertEqual(json.loads(path.read_text()), state)
            self.assertEqual(stat.S_IMODE(path.stat().st_mode) & 0o777, 0o600)
            self.assertEqual(deploy.read_state(tmp), state)

    def test_installed_revision_reads_the_marker_or_none(self):
        """C1 prerequisite: installed_revision() reads prefix/.revision and reports
        None when the marker is absent, so pending() can bootstrap (the case
        above patches installed_revision, so the real marker reader needs its
        own pin - installed_revision(prefix) reads libexec/sofa/.revision)."""
        if deploy is None:
            return
        with tempfile.TemporaryDirectory() as tmp:
            prefix = Path(tmp) / "libexec" / "sofa"
            self.assertIsNone(deploy.installed_revision(str(prefix)),
                              "a missing marker must read as None, not as a revision")
            prefix.mkdir(parents=True)
            (prefix / deploy.REVISION_MARKER).write_text("abc1234\n")
            self.assertEqual(deploy.installed_revision(str(prefix)), "abc1234",
                             "the marker content is the installed revision")
            (prefix / deploy.REVISION_MARKER).write_text("\n")
            self.assertIsNone(deploy.installed_revision(str(prefix)),
                              "an empty marker is no evidence of an install")


if __name__ == "__main__":
    unittest.main()
