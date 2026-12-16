"""Guard: publishing a branch tolerates a diverged remote instead of a blind force.

A fresh task worktree has no remote-tracking ref for its branch, so a bare ``--force-with-lease`` refuses
("cannot force-with-lease without a remote-tracking ref"). Publishing must ask the remote what it holds and
lease exactly that commit: accepted over a stale local view, refused if the branch moves between the calls.
"""

import unittest

from diwan import Refused

from sofa.implement import Worker
from sofa.promote import Promoter

BRANCH = "sofa/task-demo"
OLD = "a" * 40
MOVED = "c" * 40
REF = "refs/heads/" + BRANCH


class FakeGit:
    """Records every git argv and answers ls-remote as the remote really stands."""

    def __init__(self, remote_sha=OLD, refuse_lease=False):
        self.remote_sha = remote_sha
        self.refuse_lease = refuse_lease
        self.calls = []

    def __call__(self, cwd, *args):
        argv = [str(a) for a in args]
        self.calls.append(argv)
        if argv and argv[0] == "ls-remote":
            return "%s\t%s" % (self.remote_sha, argv[-1]) if self.remote_sha else ""
        if "push" in argv and self.refuse_lease:
            raise Refused("push refused: stale lease info")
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


class PublishDivergenceTests(unittest.TestCase):
    def test_publish_path_tolerates_diverged_remote(self):
        fake = FakeGit()
        promoter(fake).push_branch("/tmp/tree", {"impl": {"branch": BRANCH}})
        self.assertEqual(fake.push_argv()[-1], "HEAD:" + REF)
        asked = [argv for argv in fake.calls if argv and argv[0] == "ls-remote"]
        self.assertEqual(len(asked), 1)
        self.assertEqual(asked[0][-1], REF)

    def test_push_argv_carries_explicit_lease_expect(self):
        fake = FakeGit()
        promoter(fake).push_branch("/tmp/tree", {"impl": {"branch": BRANCH}})
        argv = fake.push_argv()
        self.assertIn("--force-with-lease=%s:%s" % (REF, OLD), argv)
        self.assertNotIn("--force-with-lease", argv)

    def test_stale_lease_push_refused_raises_and_keeps_rejected_head(self):
        fake = FakeGit(refuse_lease=True)
        state = {"impl": {"branch": BRANCH,
                          "merge_conflict": {"outcome": "rejected", "rejected_head": MOVED}}}
        with self.assertRaises(Refused):
            promoter(fake).push_branch("/tmp/tree", state)
        self.assertEqual(state["impl"]["merge_conflict"]["rejected_head"], MOVED)
        self.assertEqual(state["impl"]["merge_conflict"]["outcome"], "rejected")

    def test_module_runs(self):
        self.assertTrue(callable(Worker.publish_branch))
        self.assertTrue(callable(Promoter.push_branch))


class AbsentRemoteBranchTests(unittest.TestCase):
    def test_absent_remote_branch_pushes_without_expect(self):
        fake = FakeGit(remote_sha="")
        promoter(fake).push_branch("/tmp/tree", {"impl": {"branch": BRANCH}})
        argv = fake.push_argv()
        self.assertEqual(argv[-1], "HEAD:" + REF)
        self.assertFalse(any(a.startswith("--force-with-lease") for a in argv))


class NoForge:
    """Stub lookup: no remote, no token, so push_and_open stops before any HTTP call."""

    @staticmethod
    def remote():
        return None

    @staticmethod
    def forge_token():
        return None


class PushAndOpenLeaseTests(unittest.TestCase):
    """C3: the initial ad-hoc open pushes under the same explicit lease as publishing.

    push_and_open must not keep a private blind ``--force-with-lease``: its push argv carries the
    explicit ``--force-with-lease=refs/heads/<branch>:<old-sha>`` expect, never a bare lease or a
    blind force, and keeps ``-u`` plus the sshCommand isolation. The plain-push boundary for a
    branch the remote does not hold yet stays with AbsentRemoteBranchTests on the shared helper.
    """

    def pushed(self, fake):
        worker = Worker.__new__(Worker)
        worker.git = fake
        worker.remote = NoForge.remote
        worker.forge_token = NoForge.forge_token
        state = {"impl": {"branch": BRANCH, "base": "b" * 40}}
        info = worker.push_and_open({"id": "demo"}, state, "/tmp/tree", "c" * 40)
        return info, fake.push_argv()

    def test_push_and_open_argv_carries_explicit_lease_expect(self):
        info, argv = self.pushed(FakeGit())
        self.assertIn("--force-with-lease=%s:%s" % (REF, OLD), argv)
        self.assertNotIn("--force-with-lease", argv)
        self.assertNotIn("--force", argv)
        self.assertIn("-u", argv)
        self.assertIn("core.sshCommand=ssh -F /dev/null", argv)
        self.assertFalse(info["opened"])


if __name__ == "__main__":
    unittest.main()
