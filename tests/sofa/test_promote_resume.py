"""Guards for resuming the adversarial review per perspective.

A review fans out one metered turn per perspective. A crash halfway through must not buy the finished
perspectives again, must not write a verdict set it never reached, must not replay a finished round at the
same head, and must not lose a round's comment in the window between its verdict write and its send.
Each case drives Promoter.review with the Worker seams replaced, because the behaviour under test is the
carry key, the per-perspective reuse and the announce gate, not git, the model or the forge.
"""

import json
import unittest
from unittest import mock

from sofa import carry
from sofa.promote import REVIEW, Promoter


NAMES = ["review-behavior", "review-test-evidence", "review-error-handling", "review-readability"]
HEAD_A = "a" * 40
HEAD_B = "c" * 40
BASE = "b" * 40


def _task():
    return {"id": "sofa-carry-guard", "title": "resume the review", "description": "guard the review carry"}


def _meta():
    return {"impl": {"base": BASE, "pull_request": {"number": 7}}, "done_criteria": []}


class _Store:
    """A store carrying the one attribute review() probes before it persists a perspective."""

    def update(self, *args, **kwargs):
        pass


class _CarryStore:
    """The per-step carry store in memory, keyed the way review() keys the real one."""

    def __init__(self):
        self.entries = {}

    def input_key(self, step, **parts):
        return json.dumps([step, parts], sort_keys=True, default=str)

    def load(self, m, step, key):
        return dict(self.entries.get(key, {}))

    def put(self, store, task, step, key, name, payload, cap=None):
        self.entries.setdefault(key, {})[name] = payload


def _key(store, head, checks=None, inventory=None, corrections=0):
    """The key review() computes for these inputs, through the expressions review() itself uses."""
    return store.input_key(
        REVIEW, head=head, base=BASE, names=list(NAMES),
        checks=json.dumps(checks, sort_keys=True, default=str),
        test_inventory=json.dumps(inventory or [], sort_keys=True),
        corrections=json.dumps(corrections, sort_keys=True, default=str))


class _Harness(Promoter):
    """Promoter.review with the Worker seams replaced: no git, no model, no forge."""

    def __init__(self, head, store, interrupt_after=None, comment_ok=True):
        self.store = _Store()
        self._head = head
        self._carry = store
        self._interrupt_after = interrupt_after
        self._comment_ok = comment_ok
        self.turns = []
        self.comments = []

    def tree_of(self, m):
        return "/sofa-review-harness"

    def git(self, tree, *args):
        return self._head if args[:1] == ("rev-parse",) else ""

    def diff_base(self, tree, base, head):
        return base or head

    def perspectives(self, m):
        return list(NAMES), 2

    def log(self, event, **fields):
        pass

    def finalize(self, run, out):
        pass

    def review_report(self, m, decision):
        return "review report"

    def project_validate(self, task, m, nxt, **kwargs):
        return nxt

    def decide(self, reports, names):
        return "accept", {}, {}

    def comment(self, number, body):
        self.comments.append((number, body))
        return self._comment_ok

    def model_turn(self, task, step, context, **kwargs):
        if self._interrupt_after is not None and len(self.turns) >= self._interrupt_after:
            raise RuntimeError("worker killed mid-review")
        name = context["assigned_perspective"]
        self.turns.append(name)
        return {"verdict": "LGTM", "findings": [], "evidence": name}, {"perspective": name}


def _run(harness, m):
    with mock.patch.multiple(carry, input_key=harness._carry.input_key,
                             load=harness._carry.load, put=harness._carry.put):
        return Promoter.review(harness, _task(), m)


class ReviewResumeGuards(unittest.TestCase):
    def test_review_resumes_at_first_unfinished_perspective(self):
        store = _CarryStore()
        m = _meta()
        store.entries[_key(store, HEAD_A)] = {
            name: json.dumps({"verdict": "LGTM", "findings": [], "evidence": name}) for name in NAMES[:2]}
        harness = _Harness(HEAD_A, store)
        self.assertEqual(_run(harness, m), "merge")
        self.assertEqual(harness.turns, NAMES[2:])
        self.assertEqual(m["impl"]["adversarial_review"]["verdicts"], {name: "LGTM" for name in NAMES})
        self.assertEqual(len(harness.comments), 1)

    def test_interrupted_review_posts_exactly_one_comment(self):
        store = _CarryStore()
        m = _meta()
        dead = _Harness(HEAD_A, store, interrupt_after=2)
        with self.assertRaises(RuntimeError):
            _run(dead, m)
        self.assertEqual(dead.turns, NAMES[:2])
        self.assertEqual(dead.comments, [])
        self.assertNotIn("adversarial_review", m["impl"])
        fresh = _Harness(HEAD_A, store)
        self.assertEqual(_run(fresh, m), "merge")
        self.assertEqual(fresh.turns, NAMES[2:])
        self.assertEqual(dead.comments + fresh.comments, fresh.comments)
        self.assertEqual(len(fresh.comments), 1)
        self.assertEqual(set(m["impl"]["adversarial_review"]["verdicts"]), set(NAMES))

    def test_new_head_discards_carried_reports(self):
        store = _CarryStore()
        m = _meta()
        first = _Harness(HEAD_A, store)
        self.assertEqual(_run(first, m), "merge")
        self.assertEqual(first.turns, NAMES)
        replayed = _Harness(HEAD_A, store)
        self.assertEqual(_run(replayed, m), "merge")
        self.assertEqual(replayed.turns, [])
        self.assertEqual(replayed.comments, [])
        moved = _Harness(HEAD_B, store)
        self.assertEqual(_run(moved, m), "merge")
        self.assertEqual(moved.turns, NAMES)
        self.assertEqual(m["impl"]["adversarial_review"]["head"], HEAD_B)

    def test_checks_or_inventory_change_invalidates_carry(self):
        store = _CarryStore()
        m = _meta()
        self.assertEqual(_run(_Harness(HEAD_A, store), m), "merge")
        m["impl"]["last_check"] = {"checks": {"unit-tests": "fail"}}
        rerun = _Harness(HEAD_A, store)
        self.assertEqual(_run(rerun, m), "merge")
        self.assertEqual(rerun.turns, NAMES)
        m["impl"]["last_check"] = None
        m["impl"]["test_inventory"] = ["tests/sofa/test_promote_resume.py::test_a_partial_pass_never_writes_a_verdict"]
        refreshed = _Harness(HEAD_A, store)
        self.assertEqual(_run(refreshed, m), "merge")
        self.assertEqual(refreshed.turns, NAMES)

    def test_a_checks_only_change_reruns_every_perspective(self):
        store = _CarryStore()
        m = _meta()
        first = _Harness(HEAD_A, store)
        self.assertEqual(_run(first, m), "merge")
        self.assertEqual(first.turns, NAMES)
        replayed = _Harness(HEAD_A, store)
        self.assertEqual(_run(replayed, m), "merge")
        self.assertEqual(replayed.turns, [])
        m["impl"]["last_check"] = {"checks": {"unit-tests": "fail"}}
        rerun = _Harness(HEAD_A, store)
        self.assertEqual(_run(rerun, m), "merge")
        self.assertEqual(rerun.turns, NAMES)
        m["impl"]["last_check"] = None
        m["impl"]["test_inventory"] = ["tests/sofa/test_promote_resume.py::x"]
        refreshed = _Harness(HEAD_A, store)
        self.assertEqual(_run(refreshed, m), "merge")
        self.assertEqual(refreshed.turns, NAMES)

    def test_a_partial_pass_never_writes_a_verdict(self):
        store = _CarryStore()
        m = _meta()
        dead = _Harness(HEAD_A, store, interrupt_after=2)
        with self.assertRaises(RuntimeError):
            _run(dead, m)
        self.assertNotIn("adversarial_review", m["impl"])
        snapshot = store.entries[_key(store, HEAD_A)]
        self.assertEqual(sorted(snapshot), sorted(NAMES[:2]))
        self.assertEqual(dead.comments, [])

    def test_a_verdict_less_carried_report_is_re_run(self):
        store = _CarryStore()
        m = _meta()
        store.entries[_key(store, HEAD_A)] = {
            NAMES[0]: json.dumps({"verdict": "LGTM", "findings": []}),
            NAMES[1]: json.dumps({"findings": []}),
        }
        harness = _Harness(HEAD_A, store)
        self.assertEqual(_run(harness, m), "merge")
        self.assertEqual(harness.turns, NAMES[1:])
        self.assertEqual(m["impl"]["adversarial_review"]["verdicts"][NAMES[0]], "LGTM")

    def test_a_same_head_round_reports_itself(self):
        store = _CarryStore()
        m = _meta()
        first = _Harness(HEAD_A, store)
        self.assertEqual(_run(first, m), "merge")
        self.assertEqual(len(first.comments), 1)
        m["impl"]["corrections"] = 1
        failing = _Harness(HEAD_A, store, comment_ok=False)
        self.assertEqual(_run(failing, m), "merge")
        self.assertEqual(failing.turns, NAMES)
        self.assertEqual(len(failing.comments), 1)
        restart = _Harness(HEAD_A, store)
        self.assertEqual(_run(restart, m), "merge")
        self.assertEqual(restart.turns, [])
        self.assertEqual(len(restart.comments), 1)

    def test_a_corrections_bump_at_a_fixed_head_reruns_every_perspective(self):
        store = _CarryStore()
        m = _meta()
        first = _Harness(HEAD_A, store)
        self.assertEqual(_run(first, m), "merge")
        self.assertEqual(first.turns, NAMES)
        replayed = _Harness(HEAD_A, store)
        self.assertEqual(_run(replayed, m), "merge")
        self.assertEqual(replayed.turns, [])
        m["impl"]["corrections"] = 1
        rerun = _Harness(HEAD_A, store)
        self.assertEqual(_run(rerun, m), "merge")
        self.assertEqual(rerun.turns, NAMES)


class CarryKeyDigestGuards(unittest.TestCase):
    def test_the_carry_key_digests_the_last_check_and_the_test_inventory(self):
        def key(**override):
            parts = {"head": HEAD_A, "base": BASE, "names": list(NAMES), "checks": "null",
                     "test_inventory": "[]", "corrections": "0"}
            parts.update(override)
            return carry.input_key(REVIEW, **parts)

        base = key()
        self.assertEqual(base, key())
        self.assertNotEqual(base, key(checks='{"unit-tests": "pass"}'))
        self.assertNotEqual(base, key(test_inventory='["tests/sofa/test_promote_resume.py::x"]'))
        self.assertNotEqual(base, key(corrections="1"))
        self.assertNotEqual(base, key(head=HEAD_B))


class _CommentHarness(Promoter):
    """Promoter.comment with the forge seams replaced: no network, no environment."""

    def __init__(self, token, remote=None):
        self._token = token
        self._remote = remote if remote is not None else {"host": "forge.example", "owner": "o", "repo": "r"}
        self.logs = []

    def remote(self):
        return self._remote

    def forge_token(self):
        return self._token

    def api(self, remote):
        return "https://%s/api/v1/repos/%s/%s" % (remote["host"], remote["owner"], remote["repo"])

    def log(self, event, **fields):
        self.logs.append(event)


class CommentOutcomeGuards(unittest.TestCase):
    """The real comment() must report not-sent on every path that sent nothing.

    The caller records a round as announced only on a truthy return, so a truthy return on a failed send
    silently loses the review comment. These cases execute Promoter.comment itself; the caller-side cases
    above stub it and can only pin the gate, not the contract.
    """

    def test_a_successful_send_reports_sent(self):
        harness = _CommentHarness("tok")
        calls = []
        with mock.patch("sofa.promote.local_json",
                        side_effect=lambda *a, **k: calls.append((a, k)) or ({}, {})):
            self.assertTrue(Promoter.comment(harness, 7, "review body"))
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][0][0], "https://forge.example/api/v1/repos/o/r/issues/7/comments")
        self.assertEqual(harness.logs, [])

    def test_a_failed_send_reports_not_sent(self):
        harness = _CommentHarness("tok")
        with mock.patch("sofa.promote.local_json", side_effect=OSError("connection refused")):
            self.assertFalse(Promoter.comment(harness, 7, "review body"))
        self.assertEqual(harness.logs, ["review.comment_failed"])

    def test_a_missing_credential_reports_not_sent(self):
        harness = _CommentHarness("")
        with mock.patch("sofa.promote.local_json") as send:
            self.assertFalse(Promoter.comment(harness, 7, "review body"))
        self.assertFalse(send.called)

    def test_a_missing_number_reports_not_sent(self):
        harness = _CommentHarness("tok")
        with mock.patch("sofa.promote.local_json") as send:
            self.assertFalse(Promoter.comment(harness, None, "review body"))
        self.assertFalse(send.called)
