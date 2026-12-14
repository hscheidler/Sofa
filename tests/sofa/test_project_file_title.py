"""Guards for the file subcommand's --title handling (task sofa-9b3a28c8).

The project-argument change leaves --title parsed as optional: the shared-default guard
parses a bare ``sofa file`` and stops at the project root, so a required positional would
make that case exit 2 at parse time. The missing-title check therefore lives in main()'s
dispatch, and nothing pinned it. This module is the covering check. It is a new file on
purpose: tests/sofa/test_project_optional_arg.py is protected and the implementing step
may not edit it.
"""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from sofa import project

_SRC = Path(__file__).resolve().parents[2] / "src"


def _run(*argv, cwd):
    """Run `python -m sofa.project <argv>` in cwd with the source tree importable."""
    return subprocess.run(
        [sys.executable, "-m", "sofa.project", *argv],
        capture_output=True, text=True, timeout=120, cwd=cwd,
        env=dict(os.environ, PYTHONPATH=str(_SRC), COLUMNS="200"))


class FileTitleDispatchTests(unittest.TestCase):
    """The missing-title failure stays actionable, prefixed and traceback-free."""

    def test_file_without_title_in_a_git_root_reports_the_missing_title(self):
        # The dispatch branch itself: main() catches the ValueError and names the action.
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(["git", "init", "-q", tmp], check=True,
                           capture_output=True, timeout=60)
            probe = _run("file", cwd=tmp)
        self.assertEqual(probe.returncode, 1, probe.stderr)
        self.assertNotIn("Traceback", probe.stderr)
        self.assertTrue(probe.stderr.startswith(
            "sofa file: --title is required to file an issue"), probe.stderr)

    def test_file_without_title_in_a_non_git_cwd_names_the_git_tree_first(self):
        # Pins the error ordering: the root is resolved before the subcommand validates,
        # so an unusable cwd reports the cwd and not the missing title.
        with tempfile.TemporaryDirectory() as tmp:
            probe = _run("file", cwd=tmp)
        self.assertEqual(probe.returncode, 1, probe.stderr)
        self.assertNotIn("Traceback", probe.stderr)
        self.assertTrue(probe.stderr.startswith(
            "sofa file: expected the root of a Git working tree"), probe.stderr)

    def test_empty_title_is_not_treated_as_a_missing_title(self):
        # `--title ""` keeps its pre-existing outcome: it reaches file_issue, which rejects
        # an empty title with its own message. Only an absent --title is the new error.
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(["git", "init", "-q", tmp], check=True,
                           capture_output=True, timeout=60)
            (Path(tmp) / ".sofa" / "issues").mkdir(parents=True)
            probe = _run("file", "--title", "", "--description", "body", cwd=tmp)
        self.assertEqual(probe.returncode, 1, probe.stderr)
        self.assertNotIn("Traceback", probe.stderr)
        self.assertTrue(probe.stderr.startswith(
            "sofa file: expected a nonempty title and description"), probe.stderr)

    def test_file_help_shows_the_title_as_optional(self):
        # The help shape an operator reads must match the enforcement point.
        with tempfile.TemporaryDirectory() as tmp:
            probe = _run("file", "--help", cwd=tmp)
        self.assertEqual(probe.returncode, 0, probe.stderr)
        self.assertIn("[--title", probe.stdout)
        self.assertIn("the issue title", probe.stdout)


class _DispatchSentinel(BaseException):
    """Raised through the patched project_root; stops main() before dispatch."""


class HiddenCommandDefaultTests(unittest.TestCase):
    """The two hidden project-scoped commands share the same cwd default."""

    def test_controller_and_plan_default_to_the_cwd(self):
        # _controller and _plan take their project argument from the same loop, so a
        # special-case regression on either must fail here.
        for argv in (["sofa", "_controller", "3", "4"], ["sofa", "_plan"]):
            with self.subTest(argv=argv):
                with mock.patch("sofa.project.project_root",
                                side_effect=_DispatchSentinel) as root:
                    with mock.patch("sys.argv", argv):
                        with self.assertRaises(_DispatchSentinel):
                            project.main()
                self.assertEqual(root.call_args.args[0], Path("."))


if __name__ == "__main__":
    unittest.main()
