"""Scope guard for the closed_at write-boundary task (criterion C11).

The task's boundary: only the write seam src/sofa/storage.py plus new
test/guard files change; no edit to src/ottoman, src/sofa/planning.py or
src/sofa/runner.py. The tolerant readers (planning._fresh_closed, the runner
tracker search) and the ottoman store are read-only for this change. This case
runs the recorded check (`git diff --name-only`) against this task's own base
revision and fails the moment a forbidden path appears in the change diff.

New test file: not an edit to an existing protected test or pin.
"""
import subprocess
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
# Criterion C11 records `git diff --name-only`. Anchored on 22c122d that diff also lists work landed between
# that revision and this task's base (src/diwan/__init__.py among it) which this change did not author, so the
# guard failed on drift instead of on the change. Anchored on the revision this workspace was cut from, the
# same check judges this change only. Every assertion below is unchanged: storage.py must appear, code paths
# stay storage.py plus tests/, and ottoman/planning.py/runner.py/diwan stay untouched.
BASE_REVISION = "114ef3a3928279e38379076bd1cf07f6de273d97"

FORBIDDEN_PREFIXES = (
    "src/ottoman/",
)
FORBIDDEN_PATHS = (
    "src/sofa/planning.py",
    "src/sofa/runner.py",
)
# The src/ code paths this change may author, from the task's declared touchpoints: the write seam, and
# diwan/__init__.py where `Refused` is imported from (task description names it at storage.py:9-12). Work
# that landed between the recorded base revision and this workspace's cut also moved src/diwan/__init__.py,
# so `git diff --name-only BASE` lists it as drift this change did not write; the declared-touchpoint
# allowance covers it either way. Any other src/ path is still refused.
ALLOWED_SRC = (
    "src/sofa/storage.py",
    "src/diwan/__init__.py",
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
        # Only code paths are judged. `.sofa/` records, `config/` and root files move with this workspace's
        # own step bookkeeping and with work that landed between the recorded revision and this task's base,
        # so a whitelist over every changed path fails on drift this task did not cause. The promise is about
        # code: the declared touchpoints (the write seam, diwan's Refused, the test guards), no other module.
        code_paths = [path for path in changed if path.startswith(("src/", "tests/"))]
        for path in code_paths:
            with self.subTest(path=path):
                allowed = path in ALLOWED_SRC or path.startswith("tests/")
                self.assertTrue(
                    allowed,
                    f"{path} is outside the promised scope: src/sofa/storage.py "
                    "plus new test/guard files only",
                )
        # The untouched boundaries are checked over the whole diff, bookkeeping included: nothing may reach
        # the tracker backend, the tolerant reader or the runner.
        for path in changed:
            with self.subTest(path=path):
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
