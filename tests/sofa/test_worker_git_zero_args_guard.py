"""Regression guard: Worker.git refuses zero subcommands before spawning git.

The change under this task pins the invariant that an empty argument tuple raises
``Refused`` from the guard before ``subprocess.run`` is reached, so no git process is
spawned and the refusal format's ``args[0]`` is never evaluated. The imports are made
inside the case so the module collects even when the heavier modules under test do not
import in a bare discovery pass.
"""

import unittest
from unittest import mock


class WorkerGitZeroArgsGuard(unittest.TestCase):
    def test_zero_args_raise_refused_without_spawning_git(self):
        from diwan import Refused
        from sofa.implement import Worker

        with mock.patch("sofa.implement.subprocess.run",
                        side_effect=AssertionError("git process spawned")):
            with self.assertRaises(Refused) as ctx:
                Worker.git(None, "unused-cwd")
        self.assertIn("git", str(ctx.exception).lower())

    def test_one_arg_still_runs_git(self):
        from sofa.implement import Worker

        with mock.patch("sofa.implement.subprocess.run") as run:
            run.return_value.returncode = 0
            run.return_value.stdout = " ok "
            self.assertEqual(Worker.git(None, "unused-cwd", "status"), "ok")
        self.assertEqual(run.call_args[0][0][-1], "status")
