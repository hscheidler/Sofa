"""Guards that publishing a branch never forces remote history.

A force push could overwrite commits another actor placed on a branch. ``publish_branch`` and
``push_and_open`` therefore use plain fast-forward-only pushes, and the git wrapper refuses every
force-push flag outright.
"""
import inspect
import unittest
from unittest import mock

from diwan import Refused

import sofa.implement


class PushNoForceGuard(unittest.TestCase):
    """C1: publish paths contain no force-push flag and the wrapper refuses one."""

    def test_publish_paths_have_no_force_flag(self):
        for method in (sofa.implement.Worker.publish_branch, sofa.implement.Worker.push_and_open):
            source = inspect.getsource(method)
            code = "\n".join(line.split("#", 1)[0] for line in source.splitlines())
            self.assertNotIn("--force", code)
            self.assertNotIn('"-f"', code)

    def test_git_wrapper_refuses_force_push(self):
        worker = sofa.implement.Worker.__new__(sofa.implement.Worker)
        for args in (("push", "--force", "origin", "HEAD:refs/heads/sofa/task-t"),
                     ("-c", "x=y", "push", "--quiet", "--force-with-lease=refs/heads/sofa/task-t:" + "a" * 40,
                      "origin", "HEAD:refs/heads/sofa/task-t"),
                     ("push", "-f", "origin", "HEAD:refs/heads/sofa/task-t")):
            with self.subTest(args=args), self.assertRaises(Refused):
                worker.git("/tmp/tree", *args)
        # Worker.git is also called unbound in its guard tests; the force check must not require an instance.
        with self.assertRaises(Refused):
            sofa.implement.Worker.git(None, "/tmp/tree", "push", "--force", "origin", "HEAD:refs/heads/main")


class PushAndOpenShapeGuard(unittest.TestCase):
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


class PushAndOpenBehaviourGuard(unittest.TestCase):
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

    def test_the_push_is_plain_and_uses_no_force_flags(self):
        worker = sofa.implement.Worker.__new__(sofa.implement.Worker)
        worker.remote = lambda: None
        worker.forge_token = lambda: None
        calls = []

        def fake_git(tree, *args):
            calls.append(list(args))
            return ""

        with mock.patch.object(worker, "git", create=True, side_effect=fake_git):
            info = worker.push_and_open({"id": "t"}, {"impl": {"branch": "sofa/task-t", "base": "b"}},
                                        ".", "h")
        push = next(c for c in calls if "push" in c)
        self.assertFalse(any(str(a).startswith("--force") or a == "-f" for a in push))
        self.assertIn("core.sshCommand=ssh -F /dev/null", push)
        self.assertEqual(push[-3:], ["-u", "origin", "sofa/task-t"])
        self.assertEqual(info["branch"], "sofa/task-t")


if __name__ == "__main__":
    unittest.main()
