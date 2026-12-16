"""Acceptance guards for the explicit-expect lease in ``Worker.push_and_open``.

Done criteria C1/C3/C4 (task sofa-af3d241a0db26f289860150d62e19542): the publish push
must bind its ``--force-with-lease`` to the remote head resolved by ``git ls-remote``,
the comment describing the lease must match the argv it describes, and the method's
signature and return shape stay compatible for its callers. These cases are red on the
pre-implement revision and green after it; they are the protected sensors of this task.
"""
import inspect
import unittest
from unittest import mock

import sofa.implement


class PushAndOpenLeaseGuard(unittest.TestCase):
    """C1: every --force-with-lease in push_and_open carries an expect clause or is absent."""

    def test_push_and_open_has_no_bare_force_with_lease(self):
        source = inspect.getsource(sofa.implement.Worker.push_and_open)
        self.assertIn("push_and_open", source)  # resolved the real method, not a stub
        bare = [line for line in source.splitlines()
                if "--force-with-lease" in line and "--force-with-lease=" not in line]
        self.assertEqual(
            bare, [],
            "bare --force-with-lease found; bind the lease to the ls-remote sha: " + repr(bare))


class PushAndOpenLeaseCommentGuard(unittest.TestCase):
    """C3: the inline comment's claim about the lease matches the push argv it describes."""

    def test_no_comment_claims_the_lease_refuses_a_moved_branch_unless_the_argv_binds_it(self):
        source = inspect.getsource(sofa.implement.Worker.push_and_open)
        # The argv scan reads only non-comment lines: a comment naming the bound flag must not
        # satisfy the scan, or the stale-claim check can never fire for the comment it targets.
        code = "\n".join(line.split("#", 1)[0] for line in source.splitlines())
        argv_binds_lease = "--force-with-lease=" in code
        claims_refusal = "refuses if someone else moved the branch" in source
        self.assertFalse(
            claims_refusal and not argv_binds_lease,
            "comment claims the lease refuses a moved branch but the argv binds no expect head")


class PushAndOpenLeaseShapeGuard(unittest.TestCase):
    """C4: signature, return keys and call sites stay compatible."""

    def test_push_and_open_signature_return_keys_and_callers_unchanged(self):
        import sofa.promote
        self.assertEqual(
            list(inspect.signature(sofa.implement.Worker.push_and_open).parameters),
            ["self", "task", "m", "tree", "head"])
        source = inspect.getsource(sofa.implement.Worker.push_and_open)
        self.assertIn("dict(branch=branch, head=head, base=m[\"impl\"][\"base\"], opened=False)", source)
        self.assertIn("self.push_and_open(task, m, tree, head)", inspect.getsource(sofa.implement.Worker.prepare_review))
        self.assertIn("self.push_and_open(task, m, tree,", inspect.getsource(sofa.promote.Promoter.merge))


class PushAndOpenLeaseBehaviourGuard(unittest.TestCase):
    """C4: return dict and pull-request fallback stay compatible under a fake git wrapper."""

    def test_push_and_open_returns_contract_keys_and_opens_no_pull_request_without_a_token(self):
        worker = sofa.implement.Worker.__new__(sofa.implement.Worker)
        worker.remote = lambda: None
        worker.forge_token = lambda: None
        with mock.patch.object(worker, "git", create=True) as git:
            git.return_value = ""
            info = worker.push_and_open({"id": "t"}, {"impl": {"branch": "sofa/task-t", "base": "b"}},
                                        ".", "h")
        self.assertEqual(info["branch"], "sofa/task-t")
        self.assertEqual(info["head"], "h")
        self.assertEqual(info["base"], "b")
        self.assertFalse(info["opened"])

    def test_the_push_binds_its_lease_to_the_remote_head_it_read(self):
        worker = sofa.implement.Worker.__new__(sofa.implement.Worker)
        worker.remote = lambda: None
        worker.forge_token = lambda: None
        sha = "a" * 40
        calls = []

        def fake_git(tree, *args):
            calls.append(list(args))
            return sha + "\trefs/heads/sofa/task-t" if "ls-remote" in args else ""

        with mock.patch.object(worker, "git", create=True, side_effect=fake_git):
            info = worker.push_and_open({"id": "t"}, {"impl": {"branch": "sofa/task-t", "base": "b"}},
                                        ".", "h")
        lease = "--force-with-lease=refs/heads/sofa/task-t:" + sha
        push = next(c for c in calls if "push" in c)
        self.assertIn(lease, push)
        self.assertEqual(push[push.index("--quiet") + 1], lease)   # between --quiet and -u origin
        self.assertEqual(push[-3:], ["-u", "origin", "sofa/task-t"])
        self.assertEqual(info["branch"], "sofa/task-t")

    def test_ls_remote_ignores_misowned_system_ssh_config(self):
        worker = sofa.implement.Worker.__new__(sofa.implement.Worker)
        worker.remote = lambda: None
        worker.forge_token = lambda: None
        calls = []

        def fake_git(tree, *args):
            calls.append(list(args))
            return ""

        with mock.patch.object(worker, "git", create=True, side_effect=fake_git):
            worker.push_and_open({"id": "t"}, {"impl": {"branch": "sofa/task-t", "base": "b"}}, ".", "h")
        lookup = next(c for c in calls if "ls-remote" in c)
        push = next(c for c in calls if "push" in c)
        self.assertIn("core.sshCommand=ssh -F /dev/null", lookup)
        self.assertIn("core.sshCommand=ssh -F /dev/null", push)

    def test_a_sha256_remote_head_is_leased_too(self):
        worker = sofa.implement.Worker.__new__(sofa.implement.Worker)
        worker.remote = lambda: None
        worker.forge_token = lambda: None
        sha = "b" * 64
        calls = []

        def fake_git(tree, *args):
            calls.append(list(args))
            return sha + "\trefs/heads/sofa/task-t" if "ls-remote" in args else ""

        with mock.patch.object(worker, "git", create=True, side_effect=fake_git):
            worker.push_and_open({"id": "t"}, {"impl": {"branch": "sofa/task-t", "base": "b"}}, ".", "h")
        push = next(c for c in calls if "push" in c)
        self.assertIn("--force-with-lease=refs/heads/sofa/task-t:" + sha, push)

    def test_an_empty_or_unexpected_remote_answer_pushes_without_a_lease(self):
        for answer in ("", "not-a-sha\trefs/heads/sofa/task-t"):
            worker = sofa.implement.Worker.__new__(sofa.implement.Worker)
            worker.remote = lambda: None
            worker.forge_token = lambda: None
            calls = []

            def fake_git(tree, *args, _answer=answer):
                calls.append(list(args))
                return _answer if "ls-remote" in args else ""

            with mock.patch.object(worker, "git", create=True, side_effect=fake_git):
                worker.push_and_open({"id": "t"}, {"impl": {"branch": "sofa/task-t", "base": "b"}}, ".", "h")
            push = next(c for c in calls if "push" in c)
            self.assertFalse([a for a in push if a.startswith("--force-with-lease")], answer)
            self.assertEqual(push[-3:], ["-u", "origin", "sofa/task-t"])


if __name__ == "__main__":
    unittest.main()
