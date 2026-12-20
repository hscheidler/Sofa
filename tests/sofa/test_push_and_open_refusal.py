"""Executable guards that a git refusal propagates out of ``Worker.push_and_open``.

A ``Refused`` raised by the git wrapper during the publish push must surface unchanged. A future edit
that wrapped the push in try/except would report an unpublished branch as a success with every check
green, so this case drives the push with a git fake raising the wrapper's own refusal.
"""
import unittest
from unittest import mock

from diwan import Refused

import sofa.implement


TASK = {"id": "t"}
M = {"impl": {"branch": "sofa/task-t", "base": "b"}}
REFUSAL = "git push exited 1: refused"


def worker():
    w = sofa.implement.Worker.__new__(sofa.implement.Worker)
    w.remote = lambda: None
    w.forge_token = lambda: None
    return w


class PushAndOpenRefusalGuard(unittest.TestCase):
    def test_a_refused_push_propagates(self):
        w = worker()
        calls = []

        def fake_git(tree, *args):
            calls.append(list(args))
            raise Refused(REFUSAL)

        with mock.patch.object(w, "git", create=True, side_effect=fake_git):
            with self.assertRaises(Refused) as caught:
                w.push_and_open(TASK, M, ".", "h")
        self.assertIn("refused", str(caught.exception))
        self.assertTrue(any("push" in c for c in calls))


if __name__ == "__main__":
    unittest.main()
