"""Guard: the diff renderer must reach git through candidate_checks.git, unchanged.

Carries the plan promise that render_diff calls candidate_checks.git with fixed
argv, and that candidate_checks.git keeps its own contract (fixed -c flags, -C
directory, decoded output). The renderer module does not exist yet; this guard
pins the boundary it must consume.
"""

import unittest
from unittest import mock

from sofa import candidate_checks


class GitContractGuard(unittest.TestCase):
    """Pins the candidate_checks.git contract the diff renderer consumes."""

    def test_git_keeps_its_fixed_argv_and_decoded_output(self):
        with mock.patch.object(candidate_checks, "subprocess") as subprocess:
            subprocess.check_output.return_value = b"head\n"
            output = candidate_checks.git("/repo", "diff", "a", "b")
        self.assertEqual(output, "head")
        (argv,), kwargs = subprocess.check_output.call_args
        fixed = ["git", "-c", "core.hooksPath=/dev/null",
                 "-c", "commit.gpgSign=false", "-C", "/repo"]
        self.assertEqual(argv[:7], fixed)
        self.assertEqual(argv[7:], ["diff", "a", "b"])
        self.assertEqual(kwargs, {"input": None})


if __name__ == "__main__":
    unittest.main()
