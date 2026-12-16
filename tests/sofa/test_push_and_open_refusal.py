"""Executable guards that a git refusal propagates out of ``Worker.push_and_open``.

Task sofa-af3d241a0db26f289860150d62e19542 invariant: a ``Refused`` raised by the git wrapper during
``git ls-remote`` or during the publish push must surface unchanged. The protected acceptance file
(``test_push_and_open_lease.py``) pins the argv shape by source text only; a future edit that wrapped
either new call in try/except would report an unpublished branch as a success with every check green,
so these cases drive both calls with a git fake raising the wrapper's own refusal.
"""
import unittest
from unittest import mock

from diwan import Refused

import sofa.implement


TASK = {"id": "t"}
M = {"impl": {"branch": "sofa/task-t", "base": "b"}}
SHA = "a" * 40
REFUSAL = "git push exited 1: refused"


def worker():
    w = sofa.implement.Worker.__new__(sofa.implement.Worker)
    w.remote = lambda: None
    w.forge_token = lambda: None
    return w


class PushAndOpenRefusalGuard(unittest.TestCase):
    def test_a_refused_ls_remote_propagates(self):
        w = worker()
        with mock.patch.object(w, "git", create=True,
                               side_effect=Refused("git ls-remote exited 128: no remote")):
            with self.assertRaises(Refused) as caught:
                w.push_and_open(TASK, M, ".", "h")
        self.assertIn("ls-remote", str(caught.exception))

    def test_a_refused_push_propagates(self):
        w = worker()
        calls = []

        def fake_git(tree, *args):
            calls.append(list(args))
            if args and args[0] == "ls-remote":
                return SHA + "\trefs/heads/sofa/task-t"
            raise Refused(REFUSAL)

        with mock.patch.object(w, "git", create=True, side_effect=fake_git):
            with self.assertRaises(Refused) as caught:
                w.push_and_open(TASK, M, ".", "h")
        self.assertIn("refused", str(caught.exception))
        self.assertTrue(any("push" in c for c in calls))


if __name__ == "__main__":
    unittest.main()
