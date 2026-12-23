"""Regression guards for the empty-argv guard in Worker.git (sofa-d939d08d88bf5e2fb4ea92b6e54f71ed).

The protected reproduction sensor (tests/sofa/test_worker_git_no_args.py) pins that zero-arg
Worker.git raises Refused; it is not touched here. These cases pin the boundaries promised
around it: valid calls keep the documented git argv, the rc!=0 refusal keeps naming args[0],
and the zero-arg refusal spawns no subprocess.
"""
import unittest
from unittest import mock

from diwan import Refused
from sofa.implement import Worker


def _completed(returncode, stdout="", stderr=""):
    return type("Completed", (), {"returncode": returncode, "stdout": stdout, "stderr": stderr})()


class WorkerGitGuardTests(unittest.TestCase):
    def test_zero_arg_git_refuses_without_spawning_a_subprocess(self):
        # Criterion C1: zero-arg Worker.git raises Refused with no subprocess spawned. The
        # refusal must precede subprocess.run, or the rc!=0 branch raises IndexError on args[0].
        with mock.patch("sofa.implement.subprocess.run") as run:
            with self.assertRaises(Refused):
                Worker.git(None, "/tmp")
        run.assert_not_called()

    def test_rc_refusal_names_the_git_subcommand_before_exited(self):
        # Criterion C5: the rc!=0 refusal must START with "git <subcommand> exited", so dropping
        # args[0] from the format is caught even when the captured stderr repeats the subcommand.
        with mock.patch("sofa.implement.subprocess.run",
                        lambda argv, **kwargs: _completed(128, stderr="fatal: bad object")):
            with self.assertRaises(Refused) as refused:
                Worker.git(None, "/repo", "rev-parse", "HEAD")
        self.assertTrue(str(refused.exception).startswith("git rev-parse exited 128"))

    def test_nonempty_args_keep_the_git_argv_and_rc_refusal_format(self):
        # Criterion C5: the git argv and the rc!=0 refusal format are unchanged.
        calls = []

        def fake_run(argv, **kwargs):
            index = len(calls)
            calls.append((list(argv), kwargs))
            return _completed(0 if index == 0 else 128, stdout="abc123\n", stderr="fatal: bad rev-parse")

        with mock.patch("sofa.implement.subprocess.run", fake_run):
            self.assertEqual(Worker.git(None, "/repo", "rev-parse", "HEAD"), "abc123")
            with self.assertRaises(Refused) as refused:
                Worker.git(None, "/repo", "rev-parse", "HEAD")
        argv, kwargs = calls[0]
        self.assertEqual(argv, ["git", "-c", "core.hooksPath=/dev/null", "-c", "commit.gpgSign=false",
                                "-C", "/repo", "rev-parse", "HEAD"])
        self.assertTrue(kwargs.get("capture_output"))
        self.assertTrue(kwargs.get("text"))
        self.assertIn("rev-parse", str(refused.exception))
        self.assertIn("exited 128", str(refused.exception))

    def test_the_git_spawn_passes_no_timeout_so_timeoutexpired_cannot_escape(self):
        # Criterion C8: the subprocess.run call on this path keeps no timeout, so a
        # hung git blocks instead of producing a TimeoutExpired, which the
        # Refused-only catch channel in every caller would never handle.
        with mock.patch("sofa.implement.subprocess.run") as run:
            run.return_value = _completed(0, stdout="abc123\n")
            Worker.git(None, "/repo", "rev-parse", "HEAD")
        _, kwargs = run.call_args
        self.assertNotIn("timeout", kwargs)


if __name__ == "__main__":
    unittest.main()
