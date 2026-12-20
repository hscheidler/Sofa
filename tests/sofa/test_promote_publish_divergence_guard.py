"""Guard: publishing a branch is always a plain fast-forward push, never a forced update.

Force flags are forbidden even for task branches: a moved remote head is refused by Git and surfaced to the
task instead of being overwritten.
"""

import unittest

from diwan import Refused

from sofa.implement import Worker
from sofa.promote import Promoter

BRANCH = "sofa/task-demo"
MOVED = "c" * 40
REF = "refs/heads/" + BRANCH


class FakeGit:
    """Records every git argv; optionally refuses the push like a moved remote branch."""

    def __init__(self, refuse_push=False):
        self.refuse_push = refuse_push
        self.calls = []

    def __call__(self, cwd, *args):
        argv = [str(a) for a in args]
        self.calls.append(argv)
        if "push" in argv and self.refuse_push:
            raise Refused("push refused: non-fast-forward")
        return ""

    def push_argv(self):
        for argv in self.calls:
            if "push" in argv:
                return argv
        raise AssertionError("no push was attempted")


def promoter(fake):
    worker = Promoter.__new__(Promoter)
    worker.git = fake
    return worker


def no_force(argv):
    return not any(token in ("--force", "-f") or str(token).startswith("--force-with-lease")
                   for token in argv)


class PublishDivergenceTests(unittest.TestCase):
    def test_publish_path_is_a_plain_fast_forward_push(self):
        fake = FakeGit()
        promoter(fake).push_branch("/tmp/tree", {"impl": {"branch": BRANCH}})
        argv = fake.push_argv()
        self.assertEqual(argv[-1], "HEAD:" + REF)
        self.assertTrue(no_force(argv))
        self.assertFalse([a for a in fake.calls if "ls-remote" in a])

    def test_remote_git_commands_ignore_misowned_system_ssh_config(self):
        # The worker runs in a user namespace where root-owned ssh_config.d fragments are refused by OpenSSH.
        # The push must bypass system config with -F /dev/null.
        fake = FakeGit()
        promoter(fake).push_branch("/tmp/tree", {"impl": {"branch": BRANCH}})
        self.assertIn("core.sshCommand=ssh -F /dev/null", fake.push_argv())

    def test_push_argv_carries_no_force_flag(self):
        fake = FakeGit()
        promoter(fake).push_branch("/tmp/tree", {"impl": {"branch": BRANCH}})
        argv = fake.push_argv()
        self.assertTrue(no_force(argv), argv)
        self.assertIn("--quiet", argv)

    def test_refused_push_raises_and_keeps_rejected_head(self):
        fake = FakeGit(refuse_push=True)
        state = {"impl": {"branch": BRANCH,
                          "merge_conflict": {"outcome": "rejected", "rejected_head": MOVED}}}
        with self.assertRaises(Refused):
            promoter(fake).push_branch("/tmp/tree", state)
        self.assertEqual(state["impl"]["merge_conflict"]["rejected_head"], MOVED)
        self.assertEqual(state["impl"]["merge_conflict"]["outcome"], "rejected")

    def test_publish_refuses_to_push_main(self):
        fake = FakeGit()
        with self.assertRaises(Refused):
            promoter(fake).push_branch("/tmp/tree", {"impl": {"branch": "main"}})
        self.assertEqual(fake.calls, [])

    def test_module_runs(self):
        self.assertTrue(callable(Worker.publish_branch))
        self.assertTrue(callable(Promoter.push_branch))


class AbsentRemoteBranchTests(unittest.TestCase):
    def test_new_branch_pushes_without_force(self):
        fake = FakeGit()
        promoter(fake).push_branch("/tmp/tree", {"impl": {"branch": BRANCH}})
        argv = fake.push_argv()
        self.assertEqual(argv[-1], "HEAD:" + REF)
        self.assertTrue(no_force(argv))

    def test_new_branch_with_tracking_keeps_upstream_link(self):
        fake = FakeGit()
        worker = Worker.__new__(Worker)
        worker.git = fake
        worker.publish_branch("/tmp/tree", BRANCH, tracking=True)
        argv = fake.push_argv()
        self.assertEqual(argv[-1], "HEAD:" + REF)
        self.assertIn("-u", argv)
        self.assertIn("core.sshCommand=ssh -F /dev/null", argv)
        self.assertTrue(no_force(argv))


class NoForge:
    """Stub lookup: no remote, no token, so push_and_open stops before any HTTP call."""

    @staticmethod
    def remote():
        return None

    @staticmethod
    def forge_token():
        return None


class PushAndOpenLeaseTests(unittest.TestCase):
    """push_and_open uses the same plain push, keeping -u and the sshCommand isolation."""

    def pushed(self, fake):
        worker = Worker.__new__(Worker)
        worker.git = fake
        worker.remote = NoForge.remote
        worker.forge_token = NoForge.forge_token
        state = {"impl": {"branch": BRANCH, "base": "b" * 40}}
        info = worker.push_and_open({"id": "demo"}, state, "/tmp/tree", "c" * 40)
        return info, fake.push_argv()

    def test_push_and_open_argv_is_plain_and_has_no_force(self):
        info, argv = self.pushed(FakeGit())
        self.assertTrue(no_force(argv), argv)
        self.assertIn("-u", argv)
        self.assertEqual(argv[-1], BRANCH)
        self.assertIn("core.sshCommand=ssh -F /dev/null", argv)
        self.assertFalse(info["opened"])

    def test_push_and_open_force_flag_is_refused(self):
        worker = Worker.__new__(Worker)
        with self.assertRaises(Refused):
            worker.git("/tmp/tree", "push", "--force-with-lease=" + REF + ":" + "a" * 40,
                       "origin", "HEAD:" + REF)


if __name__ == "__main__":
    unittest.main()
