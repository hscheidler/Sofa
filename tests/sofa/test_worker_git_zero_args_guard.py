"""Regression guard: Worker.git refuses zero subcommands before spawning git.

Worker.git validates the whole argv tuple before any subprocess call, so an empty
tuple raises ``Refused`` naming the missing subcommand and no git process is spawned.
The imports are made inside the case so the module collects even when the heavier
modules under test do not import in a bare discovery pass.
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
        self.assertEqual(str(ctx.exception), "git: no subcommand given")
