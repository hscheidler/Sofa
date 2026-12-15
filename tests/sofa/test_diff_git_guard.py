"""Guard: the diff renderer must reach git through candidate_checks.git, unchanged.

Carries the plan promise that render_diff calls candidate_checks.git with fixed
argv, and that candidate_checks.git keeps its own contract (fixed -c flags, -C
directory, decoded output). The renderer module does not exist yet; this guard
pins the boundary it must consume.
"""

import unittest
from unittest import mock

from sofa import candidate_checks
from sofa.diff import render_diff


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

    def test_render_diff_calls_git_with_the_fixed_diff_argv(self):
        with mock.patch.object(candidate_checks, "git", return_value="") as call:
            render_diff("/tree", "base0", "head0", context=12, limit=1000)
        (argv,), kwargs = call.call_args
        self.assertEqual(argv, ("/tree", "diff", "--no-ext-diff", "--no-color",
                                "--no-renames", "-U12", "base0", "head0"))
        self.assertEqual(kwargs, {})

    def test_render_diff_flows_the_context_into_the_U_flag(self):
        with mock.patch.object(candidate_checks, "git", return_value="") as call:
            render_diff("/tree", "base0", "head0", context=3, limit=1000)
        (argv,), kwargs = call.call_args
        self.assertIn("-U3", argv)
        self.assertEqual(argv[0], "/tree")
        self.assertEqual(argv[-2:], ("base0", "head0"))
        self.assertEqual(kwargs, {})


if __name__ == "__main__":
    unittest.main()
