"""Regression guards for spawn-failure normalization in Worker.git (sofa-4b919cfd0f91828dc2d9386b4eb4fc72).

The change pins one invariant: every Worker.git failure is Refused. A spawn
failure (OSError or subprocess.SubprocessError from subprocess.run) must be
normalized into Refused naming args[0] and the underlying error, never
allowed to escape as a raw exception. These cases are red until the
implement step adds the handler, then prove the normalization stays.
"""
import subprocess
import unittest
from unittest import mock

from diwan import Refused
from sofa.implement import Worker


class SpawnFailureRefusal(unittest.TestCase):
    def test_file_not_found_error_becomes_refused(self):
        # Criterion C2: a missing git binary (FileNotFoundError) is refused,
        # naming args[0] and the OS error; no raw exception escapes.
        with mock.patch("sofa.implement.subprocess.run") as run:
            run.side_effect = FileNotFoundError(2, "No such file or directory")
            with self.assertRaises(Refused) as refused:
                Worker.git(None, "/tmp", "rev-parse", "HEAD")
        message = str(refused.exception)
        self.assertIn("rev-parse", message)
        self.assertIn("FileNotFoundError", message)

    def test_subprocess_error_becomes_refused(self):
        # Criterion C3: a spawn failure reported as subprocess.SubprocessError
        # is refused the same way instead of escaping.
        with mock.patch("sofa.implement.subprocess.run") as run:
            run.side_effect = subprocess.SubprocessError("spawn failed")
            with self.assertRaises(Refused) as refused:
                Worker.git(None, "/tmp", "rev-parse", "HEAD")
        message = str(refused.exception)
        self.assertIn("rev-parse", message)
        self.assertIn("spawn failed", message)


if __name__ == "__main__":
    unittest.main()
