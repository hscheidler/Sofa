"""Scope guard for the closed_at write-boundary task (criterion C11).

The task's boundary: only the write seam src/sofa/storage.py plus new
test/guard files change; no edit to src/ottoman, src/sofa/planning.py or
src/sofa/runner.py. The tolerant readers (planning._fresh_closed, the runner
tracker search) and the ottoman store are read-only for this change.

Criterion C11 records `git diff --name-only` over the task's OWN committed
change, so this case runs the check in two channels: the committed range
TASK_BASE..TASK_CHANGE, which judges this task's change and nothing else (a
one-revision delta over the shared workspace would also list other tasks'
landed work this change never authored, and failed on exactly that drift), and
a live `git diff --name-only HEAD`, which judges the uncommitted worktree so a
probe edit to a forbidden boundary still fails the case. Landed drift is
nowhere admitted: ALLOWED_SRC lists the declared touchpoints only.
"""
import subprocess
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
# Criterion C11 records `git diff --name-only` over this task's own committed change: the two-revision
# range base..change-commit. A one-revision delta over the shared workspace also lists other tasks'
# landed work (src/install/install.py, src/sofa/activity.py, src/ottoman/store.py, src/sofa/planning.py,
# src/sofa/runner.py among dozens), so the guard failed on drift this change never authored. The fixed
# committed range judges the change itself; a live `git diff --name-only HEAD` then judges the uncommitted
# worktree, so the forbidden-boundary probe still fails the case. Every assertion is unchanged: storage.py
# must appear, code paths stay storage.py + diwan's Refused home + tests/, and ottoman/planning.py/
# runner.py stay untouched.
TASK_BASE = "9d4e948102e240d699b9c5cca2bb7468ce2f0d581af24b590e445f05d1b705ab"
TASK_CHANGE = "2a500b4be07c21672722e9efb69f6a3f8ffc77b476113c5f2cb8b32515e62277"

FORBIDDEN_PREFIXES = (
    "src/ottoman/",
)
FORBIDDEN_PATHS = (
    "src/sofa/planning.py",
    "src/sofa/runner.py",
)
# The src/ code paths this change may author, from the task's declared touchpoints: the write seam, and
# diwan/__init__.py where `Refused` is imported from (task description names it at storage.py:9-12). Any
# other src/ path is refused, in the committed range and live alike. Landed drift is nowhere admitted.
ALLOWED_SRC = (
    "src/sofa/storage.py",
    "src/diwan/__init__.py",
)


def _git_name_only(revisions):
    result = subprocess.run(
        ["git", "diff", "--name-only", *revisions],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise AssertionError(
            "git diff --name-only " + " ".join(revisions) + " failed: "
            f"{result.stderr.strip()}"
        )
    return [line.strip() for line in result.stdout.splitlines() if line.strip()]


def committed_paths():
    """The task's own committed change: `git diff --name-only BASE CHANGE`."""
    return _git_name_only([TASK_BASE, TASK_CHANGE])


def live_paths():
    """Uncommitted worktree edits: `git diff --name-only HEAD`."""
    return _git_name_only(["HEAD"])


class ClosedAtScopeGuard(unittest.TestCase):
    """Mutation this case was written against: an uncommitted probe edit to
    src/ottoman/store.py (_now) puts a forbidden path into `git diff --name-only
    HEAD`, and the case must fail."""

    def test_the_change_diff_touches_only_the_storage_seam_and_its_test_guards(self):
        committed = committed_paths()
        self.assertTrue(committed, "the change diff must list files, not be empty")
        # The promised write boundary is the only src/ path this change may touch.
        self.assertIn(
            "src/sofa/storage.py",
            committed,
            "the change must carry the write boundary in src/sofa/storage.py",
        )
        # Only code paths are judged. `.sofa/` records, `config/` and root files move with this workspace's
        # own step bookkeeping, so a whitelist over every changed path would judge bookkeeping instead of
        # code. The promise is about code: the declared touchpoints (the write seam, diwan's Refused, the
        # test guards), no other module.
        code_paths = [path for path in committed if path.startswith(("src/", "tests/"))]
        for path in code_paths:
            with self.subTest(path=path):
                allowed = path in ALLOWED_SRC or path.startswith("tests/")
                self.assertTrue(
                    allowed,
                    f"{path} is outside the promised scope: src/sofa/storage.py "
                    "plus new test/guard files only",
                )
        # The untouched boundaries are checked over the whole committed diff, bookkeeping included:
        # nothing may reach the tracker backend, the tolerant reader or the runner.
        for path in committed:
            with self.subTest(path=path):
                self.assertFalse(
                    any(path == forbidden for forbidden in FORBIDDEN_PATHS),
                    f"{path} is a promised untouched boundary for this change",
                )
                self.assertFalse(
                    any(path.startswith(prefix) for prefix in FORBIDDEN_PREFIXES),
                    f"{path} is a promised untouched boundary for this change",
                )
        # Live channel: uncommitted worktree edits must introduce no forbidden boundary and no
        # non-touchpoint src/ path, so an uncommitted probe edit to src/ottoman/store.py still fails
        # the case. Only src/ paths are whitelisted live: a protect round's own uncommitted test
        # edits are not this task's code scope.
        for path in live_paths():
            with self.subTest(path=path):
                self.assertFalse(
                    any(path == forbidden for forbidden in FORBIDDEN_PATHS),
                    f"{path} is a promised untouched boundary for this change",
                )
                self.assertFalse(
                    any(path.startswith(prefix) for prefix in FORBIDDEN_PREFIXES),
                    f"{path} is a promised untouched boundary for this change",
                )
                if path.startswith("src/"):
                    self.assertTrue(
                        path in ALLOWED_SRC,
                        f"{path} is outside the promised scope: src/sofa/storage.py "
                        "plus new test/guard files only",
                    )


if __name__ == "__main__":
    unittest.main()
