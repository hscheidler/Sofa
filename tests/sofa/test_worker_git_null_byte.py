"""Reproduction sensor for NUL-byte argv failures in Worker.git (sofa-9bf5ee22a8ab71e9ad3099db6c4679e5).

On Linux, subprocess.run raises ValueError('embedded null byte') when an argv
element carries a NUL byte. Worker.git must normalize every spawn-layer failure
into Refused naming args[0]; this module pins that contract for the ValueError
case and carries a green control for the existing SubprocessError path.
"""

import subprocess
import unittest
from unittest import mock

from diwan import Refused
from sofa.implement import Worker


class WorkerGitNullByteReproduction(unittest.TestCase):
    def test_null_byte_value_error_from_spawn_becomes_refused_naming_args0(self):
        # Criterion C1: a ValueError raised by the spawn layer (NUL byte in an
        # argv element) surfaces as Refused naming args[0] and the ValueError
        # text, never the raw ValueError.
        with mock.patch("sofa.implement.subprocess.run",
                        side_effect=ValueError("embedded null byte")):
            with self.assertRaises(Refused) as refused:
                Worker.git(None, "/repo", "status", "msg\0x")
        self.assertIn("status", str(refused.exception))
        self.assertIn("embedded null byte", str(refused.exception))

    def test_rc_refusal_names_the_git_subcommand_before_exited(self):
        # Criterion C5: a nonzero exit still refuses with "git <args[0]> exited <rc>", so a
        # dropped args[0] from the rc!=0 format is caught even when stderr repeats it.
        done = type("Completed", (), {"returncode": 1, "stdout": "", "stderr": "fatal: bad object"})()
        with mock.patch("sofa.implement.subprocess.run", lambda argv, **kwargs: done):
            with self.assertRaises(Refused) as refused:
                Worker.git(None, "/repo", "status")
        self.assertTrue(str(refused.exception).startswith("git status exited 1"))

    def test_subprocess_error_still_becomes_refused(self):
        # Green control carrying C5's promise: the documented spawn-failure
        # normalization is untouched by the change; SubprocessError still refuses.
        with mock.patch("sofa.implement.subprocess.run",
                        side_effect=subprocess.SubprocessError("x")):
            with self.assertRaises(Refused):
                Worker.git(None, "/repo", "status", "msg\0x")


if __name__ == "__main__":
    unittest.main()
