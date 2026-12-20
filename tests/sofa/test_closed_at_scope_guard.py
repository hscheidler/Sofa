"""Scope guard for the closed_at write-boundary task (criterion C11).

The task's boundary: only the write seam src/sofa/storage.py plus new
test/guard files change; no edit to src/ottoman, src/sofa/planning.py or
src/sofa/runner.py. The tolerant readers (planning._fresh_closed, the runner
tracker search) and the ottoman store are read-only for this change. This case
runs the recorded check (`git diff --name-only` against revision 22c122d) and
fails the moment a forbidden path appears in the change diff.

New test file: not an edit to an existing protected test or pin.
"""
import subprocess
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
# Recorded by criterion C11; the revision the task's diff is judged against.
BASE_REVISION = "22c122d"

FORBIDDEN_PREFIXES = (
    "src/ottoman/",
    "src/diwan/",
)
FORBIDDEN_PATHS = (
    "src/sofa/planning.py",
    "src/sofa/runner.py",
)


def changed_paths():
    result = subprocess.run(
        ["git", "diff", "--name-only", BASE_REVISION],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise AssertionError(
            f"git diff --name-only {BASE_REVISION} failed: "
            f"{result.stderr.strip()}"
        )
    return [line.strip() for line in result.stdout.splitlines() if line.strip()]


class ClosedAtScopeGuard(unittest.TestCase):
    """Mutation this case was written against: a probe edit to
    src/ottoman/store.py (_now) puts a forbidden path into the diff, and the
    case must fail."""

    def test_the_change_diff_touches_only_the_storage_seam_and_its_test_guards(self):
        changed = changed_paths()
        self.assertTrue(changed, "the change diff must list files, not be empty")
        # The promised write boundary is the only src/ path this change may touch.
        self.assertIn(
            "src/sofa/storage.py",
            changed,
            "the change must carry the write boundary in src/sofa/storage.py",
        )
        for path in changed:
            with self.subTest(path=path):
                allowed = path == "src/sofa/storage.py" or path.startswith("tests/")
                self.assertTrue(
                    allowed,
                    f"{path} is outside the promised scope: src/sofa/storage.py "
                    "plus new test/guard files only",
                )
                self.assertFalse(
                    any(path == forbidden for forbidden in FORBIDDEN_PATHS),
                    f"{path} is a promised untouched boundary for this change",
                )
                self.assertFalse(
                    any(path.startswith(prefix) for prefix in FORBIDDEN_PREFIXES),
                    f"{path} is a promised untouched boundary for this change",
                )


if __name__ == "__main__":
    unittest.main()
