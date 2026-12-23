"""protect-tests guards for boundaries the committed helper cases do not pin.

Both cases carry C1, the documented contract of the shared module-level
``git(repo, *args)`` wrapper and ``repo(root, files=None, allow_empty=False)``
bootstrap in tests/sofa/test_runner.py:

- a dict value that is a Path is the design's symlink marker, so repo() writes
  that key as a symlink pointing at the named target, never as a regular file
  holding the target name;
- the wrapper passes check=True, so a failing git call raises
  CalledProcessError instead of silently returning stripped text.

Red at base by design: the module-level helpers do not exist before the
implement step lands, so both cases fail against the unchanged tree and pass on
the candidate (differential guard proof).
"""

import subprocess
import tempfile
import unittest
from pathlib import Path

import tests.sofa.test_runner as fixture_module


class FixtureHelperBoundaryTests(unittest.TestCase):
    """Each case fails for the wrong change named in its guard entry."""

    def test_a_path_dict_value_is_written_as_a_symlink_to_its_target(self):
        # The symlink fixture the migration must keep working (WorktreeTests
        # refuses a checked-out symlink) is why repo() honours a Path value as
        # the symlink marker, so pin it against the described contract.
        self.assertTrue(
            hasattr(fixture_module, "repo"),
            "module-level repo(root, files, allow_empty) helper is absent: "
            "the shared fixture helper did not land")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            repo, revision = fixture_module.repo(
                root, {"README.md": "fixture\n", "TODO.md": Path("README.md")})
            self.assertRegex(revision, r"^[0-9a-f]{40}$")
            link = root / "repo" / "TODO.md"
            self.assertTrue(
                link.is_symlink(),
                "a Path dict value was written as a regular file: the "
                "design's symlink marker is not honoured")
            self.assertEqual(link.resolve(),
                             (root / "repo" / "README.md").resolve())
            self.assertEqual(fixture_module.git(repo, "status", "--porcelain"), "")

    def test_the_shared_git_wrapper_raises_on_a_failing_command(self):
        # The documented wrapper passes check=True; a silent wrapper would let
        # a failed bootstrap step leave a half-committed fixture the tests
        # cannot trust.
        self.assertTrue(
            hasattr(fixture_module, "git"),
            "module-level git(repo, *args) helper is absent: "
            "the shared fixture helper did not land")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            repo, _revision = fixture_module.repo(root, {"README.md": "fixture\n"})
            with self.assertRaises(subprocess.CalledProcessError):
                fixture_module.git(repo, "rev-parse", "HEAD^")


if __name__ == "__main__":
    unittest.main()
