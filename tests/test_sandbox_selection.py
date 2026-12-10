"""Selection cases for Sandbox with a fake docker harness.

Every case patches sofa.sandbox.subprocess.check_output and serves the docker
calls one Sandbox build makes in order: the docker ps rows, then the docker
inspect mount query. The two rejection cases stop after the ps rows. No docker
daemon, no writes outside the test tree.
"""

import json
import unittest
from pathlib import Path
from unittest import mock

from sofa import sandbox
from sofa.sandbox import Sandbox

MOUNTS = [{"Destination": "/home/vscode/devtools", "Name": "b-tree-devtools"}]


def fake_check_output(rows, calls):
    """Answer docker ps with rows, any later call with the inspect payload."""

    def fake(argv, **kwargs):
        calls.append(argv)
        if argv[:2] == ["docker", "ps"]:
            return "".join(row + "\n" for row in rows)
        return json.dumps(MOUNTS).encode()

    return fake


class SandboxSelectionTests(unittest.TestCase):
    """Sensors for c3-select-match-among-two, c4-resolved-path-match,
    c5-no-match-rejected and c6-multiple-matches-rejected."""

    def build(self, rows, local_checkout):
        calls = []
        with mock.patch.object(sandbox.subprocess, "check_output",
                               fake_check_output(rows, calls)):
            box = Sandbox(local_checkout)
        # one build makes exactly two docker calls: ps rows, then inspect
        self.assertEqual(2, len(calls))
        self.assertEqual(
            ["docker", "ps", "--filter", "label=devcontainer.local_folder"],
            calls[0][:4])
        return box, calls

    def test_selects_the_matching_row_among_two(self):
        box, calls = self.build(
            ["aaa\t/elsewhere", "bbb\t/workspaces/b-tree"],
            "/workspaces/b-tree")
        self.assertEqual("bbb", box.id)
        self.assertEqual(
            ["docker", "inspect", "--format", "{{json .Mounts}}"],
            calls[1][:4])
        self.assertEqual("bbb", calls[1][-1])

    def test_relative_checkout_resolves_to_the_labelled_container(self):
        repo = Path(__file__).resolve().parent.parent
        box, calls = self.build(
            ["aaa\t/elsewhere", "bbb\t" + str(repo)],
            str(repo / "sofa" / ".."))
        self.assertEqual("bbb", box.id)
        self.assertEqual("bbb", calls[1][-1])

    def test_no_matching_row_is_rejected_with_found_zero(self):
        rows = ["aaa\t/elsewhere", "bbb\t/elsewhere-too"]
        calls = []
        with mock.patch.object(sandbox.subprocess, "check_output",
                               fake_check_output(rows, calls)):
            with self.assertRaises(ValueError) as caught:
                Sandbox("/workspaces/b-tree")
        message = str(caught.exception)
        self.assertIn("expected one running devcontainer", message)
        self.assertIn("found 0", message)
        # rejected before the docker inspect call is issued
        self.assertEqual(1, len(calls))
        self.assertEqual("ps", calls[0][1])

    def test_two_matching_rows_are_rejected_with_found_two(self):
        rows = ["aaa\t/workspaces/b-tree", "bbb\t/workspaces/b-tree"]
        calls = []
        with mock.patch.object(sandbox.subprocess, "check_output",
                               fake_check_output(rows, calls)):
            with self.assertRaises(ValueError) as caught:
                Sandbox("/workspaces/b-tree")
        message = str(caught.exception)
        self.assertTrue(message.endswith("found 2"), message)
        # the two-match rejection also happens before docker inspect
        self.assertEqual(1, len(calls))
        self.assertEqual("ps", calls[0][1])


if __name__ == "__main__":
    unittest.main()
