"""Guards for the optional project argument (task sofa-9b3a28c8).

Added by protect-tests before the change exists. The required-site pins are
updated protection-owned by this protect-tests step (task sofa-54b8ee63,
criterion C4) under this run's referee authorization (restore blob
52a3f3a4, then re-apply the required-site pins): required sites keep
[project] but print no default sentence; optional sites
file/report/dashboard keep it. The file belongs to the protected set the
implementing step may not edit. Each case names the done criterion it
carries in its comment.
"""
import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from sofa import project

_SRC = Path(__file__).resolve().parents[2] / "src"
_DEFAULT_HELP = "the project root (default: the current directory)"


class _DispatchSentinel(BaseException):
    """Raised through the patched project_root; stops main() before dispatch."""


class ReproSubprocessTests(unittest.TestCase):
    """C0-repro: the original reproduction, pinned as a subprocess sensor."""

    def test_python_m_sofa_project_status_without_project_is_the_repro(self):
        # C0-repro: `python -m sofa.project status` with no project argument
        # must reach dispatch and behave as `status .` in a non-Git cwd:
        # exit 1 with the git-tree message, never argparse exit 2.
        with tempfile.TemporaryDirectory() as tmp:
            probe = subprocess.run(
                [sys.executable, "-m", "sofa.project", "status"],
                capture_output=True, text=True, timeout=120, cwd=tmp,
                env=dict(os.environ, PYTHONPATH=str(_SRC), COLUMNS="200"))
        self.assertNotIn("required: project", probe.stderr)
        self.assertTrue(probe.stderr.startswith("sofa status:"), probe.stderr)
        self.assertEqual(probe.returncode, 1)


class ChangedCommandHelpTests(unittest.TestCase):
    """C1/C2: every changed command's help offers the optional argument."""

    def test_launch_help_keeps_the_optional_project_argument_and_omits_the_default_sentence(self):
        # C1-launch-help: the verify-done command itself, run as a subprocess.
        # Protection-owned pin update, sofa-54b8ee63 criterion C4: the root
        # sentence lives once on _PROJECT_HELP (src/sofa/project.py:184) and
        # only optional sites print it, so a required site such as launch
        # keeps [project] but no sentence.
        with tempfile.TemporaryDirectory() as tmp:
            probe = subprocess.run(
                [sys.executable, "-m", "sofa.project", "launch", "--help"],
                capture_output=True, text=True, timeout=120, cwd=tmp,
                env=dict(os.environ, PYTHONPATH=str(_SRC), COLUMNS="200"))
        self.assertEqual(probe.returncode, 0, probe.stderr)
        self.assertRegex(probe.stdout, r"\[project\]")
        self.assertNotIn(_DEFAULT_HELP, probe.stdout)

    def test_every_other_changed_command_help_omits_the_default_sentence(self):
        # C2-all-commands-help: status, shutdown, init and import-chufu-todo
        # parsed through sofa.project with sys.argv patched; each exits 0 and
        # its help offers [project]. Protection-owned pin update,
        # sofa-54b8ee63 criterion C4: these are required sites, so the shared
        # default sentence is not printed; optional sites
        # file/report/dashboard keep it.
        for command in ("status", "shutdown", "init", "import-chufu-todo"):
            with mock.patch.dict(os.environ, {"COLUMNS": "200"}):
                with self.subTest(command=command):
                    out = io.StringIO()
                    with mock.patch("sys.argv", ["sofa", command, "--help"]):
                        with mock.patch("sys.stdout", out):
                            with self.assertRaises(SystemExit) as stopped:
                                project.main()
                    self.assertEqual(stopped.exception.code, 0)
                    self.assertRegex(out.getvalue(), r"\[project\]")
                    # Required site: the argument is still declared once
                    # through _add_project_argument, but its help text is
                    # terse (src/sofa/project.py:184-195).
                    self.assertNotIn(_DEFAULT_HELP, out.getvalue())


class OmissionDispatchTests(unittest.TestCase):
    """C3: an omitted project reaches dispatch, never argparse exit 2."""

    def test_status_without_project_reaches_dispatch_in_process(self):
        # C3-omission-reaches-dispatch: in a temp directory that is not a Git
        # worktree, `sofa status` with no project exits 1 with the git-tree
        # message; no required-project usage error and no traceback.
        with tempfile.TemporaryDirectory() as tmp:
            previous = os.getcwd()
            os.chdir(tmp)
            try:
                errors = io.StringIO()
                with mock.patch("sys.argv", ["sofa", "status"]):
                    with mock.patch("sys.stderr", errors):
                        returned = project.main()
            finally:
                os.chdir(previous)
        self.assertEqual(returned, 1)
        self.assertNotIn("required: project", errors.getvalue())
        self.assertNotIn("Traceback", errors.getvalue())
        self.assertTrue(errors.getvalue().startswith(
            "sofa status: expected the root of a Git working tree"),
            errors.getvalue())


class SharedDefaultTests(unittest.TestCase):
    """C5: every project-scoped subcommand shares the cwd default.

    The gateway takes no project argument and stays untouched; the sentinel
    stops main() at project_root, so nothing dispatches.
    """

    def test_every_project_scoped_command_defaults_to_the_cwd(self):
        # C5-regression-existing-defaults: report, file and dashboard keep
        # their existing default and the changed commands join it.
        defaults = {}
        for command in ("report", "file", "dashboard", "init",
                        "import-chufu-todo", "launch", "shutdown", "status"):
            defaults[command] = self._project_seen_by_dispatch(command)
        self.assertEqual(set(defaults.values()), {Path(".")})

    def _project_seen_by_dispatch(self, command):
        with mock.patch("sofa.project.project_root",
                        side_effect=_DispatchSentinel) as root:
            with mock.patch("sys.argv", ["sofa", command]):
                with mock.patch("sys.stderr", io.StringIO()):
                    with self.assertRaises(_DispatchSentinel):
                        project.main()
        return root.call_args.args[0]


if __name__ == "__main__":
    unittest.main()
