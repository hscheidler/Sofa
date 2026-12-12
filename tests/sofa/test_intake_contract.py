"""Regression guards pinning the intake contract defaults (C9 and C10).

Task sofa-d16e3492023c3f47e4c883f74c18305d sends two questions to the product
owner. Until the gate answers, the design defaults hold and these guards pin
them: (C9) any path inside a git work tree is accepted as --checkout; (C10)
blocked failures keep the existing channel - non-zero exit with
`intake blocked:` on stderr.
"""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
GIT_ENV = {
    "GIT_AUTHOR_NAME": "guard",
    "GIT_AUTHOR_EMAIL": "guard@example.invalid",
    "GIT_COMMITTER_NAME": "guard",
    "GIT_COMMITTER_EMAIL": "guard@example.invalid",
}


def _intake(args):
    return subprocess.run(
        [sys.executable, "-m", "sofa.intake", *args],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
    )


def _git(workdir, *args):
    subprocess.run(
        ["git", *args],
        cwd=str(workdir),
        check=True,
        capture_output=True,
        env={**os.environ, **GIT_ENV},
    )


def _run_blocked(checkout, workspace, tmp):
    return _intake([
        "--checkout", str(checkout),
        "--workspace", str(workspace),
        "--endpoint", "http://127.0.0.1:9",
        "--token-file", str(Path(tmp) / "token"),
        "--all",
    ])


class TestIntakeBlockedChannel(unittest.TestCase):
    """C10-error-channel: keep `intake blocked:` + non-zero exit when blocked."""

    def test_blocked_failure_exits_nonzero_with_intake_blocked_prefix(self):
        # Workspace inside the checkout trips the guard in main() before any
        # git or Store call, so the blocked channel is reached with no network.
        with tempfile.TemporaryDirectory() as tmp:
            checkout = Path(tmp) / "checkout"
            checkout.mkdir()
            proc = _run_blocked(checkout, checkout / "workstore", tmp)
            self.assertNotEqual(proc.returncode, 0, proc.stderr)
            self.assertTrue(proc.stderr.startswith("intake blocked:"), proc.stderr)
            self.assertIn("work store", proc.stderr)


class TestCheckoutSubdirectorySemantics(unittest.TestCase):
    """C9-subdirectory-semantics: a subdirectory of a work tree is valid --checkout."""

    def test_checkout_may_be_a_subdirectory_of_a_git_work_tree(self):
        # No TODO.md is pinned, so the run blocks on the git pathspec failure:
        # proof it got past checkout validation. A root-only --show-toplevel
        # equality check would reject the subdirectory naming --checkout
        # before git show runs, and this guard would fail.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "repo"
            sub = root / "src" / "deep"
            sub.mkdir(parents=True)
            _git(root, "init")
            (root / "README.md").write_text("no TODO.md pinned here\n")
            _git(root, "add", "README.md")
            _git(root, "commit", "-m", "init")
            workstore = Path(tmp) / "workstore"
            workstore.mkdir()
            proc = _run_blocked(sub, workstore, tmp)
            self.assertNotEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("TODO.md", proc.stderr, proc.stderr)
            self.assertNotIn("--checkout", proc.stderr, proc.stderr)


if __name__ == "__main__":
    unittest.main()
