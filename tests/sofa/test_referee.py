"""Referee adjudication and automatic parked-task triage."""

import tempfile
import unittest
from pathlib import Path

from sofa.implement import Worker
from sofa.remediation import triage_parked


def worker(git=None):
    w = Worker.__new__(Worker)
    w.repo, w.state = Path("."), Path(".")
    w.store, w.ledger = None, None
    w.op, w.p, w.files, w.versions = {}, {}, {}, {}
    w.stamp, w.path = "stamp", Path("step.jsonl")
    w.log = lambda *a, **k: None
    w.bands = []
    w.risk = {"low": {"verify_rounds_max": 2}, "medium": {"verify_rounds_max": 3}}
    w.severity = {}
    if git is not None:
        w.git = git
    return w


def task(**sofa):
    return {"id": "sofa-1", "updated": "2026-12-15T00:00:00Z",
            "metadata": {"sofa": sofa}}


class RefereeDecisionTests(unittest.TestCase):
    def _request(self, m, kind="correction_limit", resume="implement"):
        m["impl"]["referee_request"] = {"kind": kind, "reason": "blocked", "resume": resume, "round": 1}
        m.setdefault("impl", {})["referee_rounds"] = 1

    def test_allow_exception_grants_a_narrow_path_and_resets_the_budget(self):
        w = worker()
        t = task(touchpoints=["src/sofa/a.py"], impl={"corrections": 3, "last_correction": "blocked"})
        m = t["metadata"]["sofa"]
        self._request(m, kind="correction_limit")
        out = {"decision": "allow_exception", "root_cause": "existing test must be updated",
               "allowed_paths": ["tests/sofa/test_a.py"],
               "instruction": "update the expected value in tests/sofa/test_a.py and implement the fix"}
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            (tree / "tests" / "sofa").mkdir(parents=True)
            (tree / "tests" / "sofa" / "test_a.py").write_text("x = 1\n", encoding="utf-8")
            self.assertEqual(w.apply_model_step(t, m, "referee", out, tree), "implement")
        self.assertIn("tests/sofa/test_a.py", m["touchpoints"])
        self.assertIn("src/sofa/a.py", m["touchpoints"])
        # A referee exception grants exactly one focused extra round, not a full budget reset.
        self.assertEqual(m["impl"]["corrections"], max(0, w.correction_limit(m) - 1))
        self.assertEqual(m["impl"]["referee_directive"]["decision"], "allow_exception")
        self.assertIn("tests/sofa/test_a.py", m["impl"]["referee_directive"]["paths"])
        self.assertIsNone(m["impl"].get("referee_request"))
        self.assertTrue(m["impl"]["referee_history"])

    def test_protected_test_exception_also_gets_one_bounded_extra_round(self):
        # Triage creates protected_test_exception requests with corrections already over the cap. The
        # allowed continuation must grant one focused round, not leave the task immediately over budget.
        w = worker()
        t = task(touchpoints=["src/sofa/a.py"],
                 impl={"corrections": 6, "last_correction": "the guard test(s) tests/sofa/test_a.py "
                                                            "are protected and outside this task's permitted files"})
        m = t["metadata"]["sofa"]
        self._request(m, kind="protected_test_exception", resume="protect-tests")
        out = {"decision": "allow_exception", "root_cause": "extend the guard",
               "allowed_paths": ["tests/sofa/test_a.py"], "instruction": "edit the guard in protect-tests"}
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            (tree / "tests" / "sofa").mkdir(parents=True)
            (tree / "tests" / "sofa" / "test_a.py").write_text("x = 1\n", encoding="utf-8")
            self.assertEqual(w.apply_model_step(t, m, "referee", out, tree), "protect-tests")
        self.assertIn("tests/sofa/test_a.py", m["touchpoints"])
        self.assertEqual(m["impl"]["corrections"], max(0, w.correction_limit(m) - 1))
        self.assertEqual(m["impl"]["referee_directive"]["decision"], "allow_exception")

    def test_retry_resets_corrections_and_returns_the_requested_cursor(self):
        w = worker()
        t = task(touchpoints=[], impl={"corrections": 3})
        m = t["metadata"]["sofa"]
        self._request(m, resume="protect-tests")
        out = {"decision": "retry", "root_cause": "stale guard mutation preimage",
               "allowed_paths": [], "instruction": "re-declare the guard mutation against the current line"}
        self.assertEqual(w.apply_model_step(t, m, "referee", out, "."), "protect-tests")
        self.assertEqual(m["impl"]["corrections"], max(0, w.correction_limit(m) - 1))
        self.assertEqual(m["impl"]["referee_directive"]["decision"], "retry")

    def test_park_opens_a_human_gate_for_the_operator_decision(self):
        w = worker()
        t = task(touchpoints=[], impl={"corrections": 3})
        m = t["metadata"]["sofa"]
        self._request(m, kind="protected_test_exception")
        out = {"decision": "park", "root_cause": "reviewer rejects the scope change",
               "allowed_paths": [], "instruction": "operator must decide whether to widen the task scope"}
        self.assertEqual(w.apply_model_step(t, m, "referee", out, "."), "human-gate")
        self.assertNotIn("park_reason", m)
        self.assertEqual(m["decision"]["state"], "waiting")
        self.assertEqual(m["decision"]["resume"], "implement")
        self.assertIn("reviewer rejects the scope change", m["decision"]["question"])
        self.assertIn("operator must decide whether to widen the task scope", m["decision"]["question"])
        self.assertIsNone(m["impl"].get("referee_request"))

    def test_allowed_path_line_suffix_is_normalized(self):
        w = worker()
        t = task(touchpoints=[], impl={"corrections": 1})
        m = t["metadata"]["sofa"]
        self._request(m)
        out = {"decision": "allow_exception", "root_cause": "x",
               "allowed_paths": ["tests/sofa/test_a.py:71-77"],
               "instruction": "edit"}
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            (tree / "tests" / "sofa").mkdir(parents=True)
            (tree / "tests" / "sofa" / "test_a.py").write_text("x = 1\n", encoding="utf-8")
            self.assertEqual(w.apply_model_step(t, m, "referee", out, tree), "implement")
        self.assertIn("tests/sofa/test_a.py", m["touchpoints"])

    def test_unsafe_or_missing_referee_path_is_refused(self):
        w = worker()
        t = task(touchpoints=[], impl={"corrections": 1})
        m = t["metadata"]["sofa"]
        self._request(m)
        out = {"decision": "allow_exception", "root_cause": "x", "allowed_paths": ["../escape.py"],
               "instruction": "edit"}
        with self.assertRaises(Exception):
            w.apply_model_step(t, m, "referee", out, ".")


class CorrectionRoutingTests(unittest.TestCase):
    def test_exhausted_correction_budget_goes_to_referee_once(self):
        w = worker()
        t = task(assessment={"change_risk": "low"}, impl={"corrections": 2})
        m = t["metadata"]["sofa"]
        self.assertEqual(w.correct(t, m, "check-build failed: x"), "referee")
        self.assertEqual(m["impl"]["referee_request"]["kind"], "correction_limit")
        self.assertEqual(m["impl"]["referee_rounds"], 1)
        self.assertNotIn("park_reason", m)

    def test_referee_round_cap_opens_a_human_gate(self):
        w = worker()
        from sofa.implement import REFEREE_LIMIT
        t = task(assessment={"change_risk": "low"},
                 impl={"corrections": 2, "referee_rounds": REFEREE_LIMIT})
        m = t["metadata"]["sofa"]
        self.assertEqual(w.correct(t, m, "check-build failed: x"), "human-gate")
        self.assertNotIn("park_reason", m)
        self.assertEqual(m["decision"]["state"], "waiting")
        self.assertEqual(m["decision"]["resume"], "implement")
        self.assertIn("Correction limit 2 reached", m["decision"]["question"])

    def test_stale_baseline_fast_forwards_only_from_the_branch_base(self):
        calls = []
        head = {"sha": "a" * 40}

        def git(tree, *args):
            calls.append(args)
            if args[:2] == ("-c", "core.sshCommand=ssh -F /dev/null"):
                args = args[2:]
            if args[0] == "rev-parse" and args[-1] == "HEAD":
                return head["sha"]
            if args[0] == "rev-parse" and args[-1] == "origin/main":
                return "b" * 40
            if args[0] == "fetch":
                return ""
            if args[0] == "merge":
                head["sha"] = "b" * 40
                return ""
            raise AssertionError(args)

        w = worker(git)
        t = task(impl={"base": "a" * 40, "head": "a" * 40})
        m = t["metadata"]["sofa"]
        self.assertTrue(w.rebase_baseline(t, ".", m))
        self.assertEqual(m["impl"]["base"], "b" * 40)
        self.assertEqual(m["impl"]["head"], "b" * 40)
        self.assertIn("--ff-only", [a for c in calls for a in c])
        self.assertTrue(any(c[:2] == ("-c", "core.sshCommand=ssh -F /dev/null") for c in calls))

    def test_fresh_branch_on_diverged_store_commit_resets_to_origin_main(self):
        from diwan import Refused
        calls = []
        head = {"sha": "a" * 40}

        def git(tree, *args):
            calls.append(args)
            if args[:2] == ("-c", "core.sshCommand=ssh -F /dev/null"):
                args = args[2:]
            if args[0] == "rev-parse" and args[-1] == "HEAD":
                return head["sha"]
            if args[0] == "rev-parse" and args[-1] == "origin/main":
                return "b" * 40
            if args[0] in ("fetch",):
                return ""
            if args[0] == "merge":
                raise Refused("fatal: Not possible to fast-forward, aborting.")
            if args[0] == "status":
                return ""
            if args[0] == "reset":
                head["sha"] = "b" * 40
                return ""
            raise AssertionError(args)

        w = worker(git)
        t = task(impl={"base": "a" * 40, "head": "a" * 40})
        m = t["metadata"]["sofa"]
        self.assertTrue(w.rebase_baseline(t, ".", m))
        self.assertEqual(m["impl"]["base"], "b" * 40)
        self.assertEqual(m["impl"]["head"], "b" * 40)
        self.assertIn(("reset", "--hard", "origin/main"), calls)

    def test_fresh_branch_ahead_of_origin_main_resets_when_merge_ff_is_a_noop(self):
        # A local snapshot commit ahead of origin/main makes `merge --ff-only origin/main` report success
        # without moving HEAD; the stale baseline must still be replaced by origin/main before checks run.
        calls = []
        head = {"sha": "a" * 40}

        def git(tree, *args):
            calls.append(args)
            if args[:2] == ("-c", "core.sshCommand=ssh -F /dev/null"):
                args = args[2:]
            if args[0] == "rev-parse" and args[-1] == "HEAD":
                return head["sha"]
            if args[0] == "rev-parse" and args[-1] == "origin/main":
                return "b" * 40
            if args[0] == "fetch":
                return ""
            if args[0] == "merge":
                return "Already up to date."
            if args[0] == "status":
                return ""
            if args[0] == "reset":
                head["sha"] = "b" * 40
                return ""
            raise AssertionError(args)

        w = worker(git)
        t = task(impl={"base": "a" * 40, "head": "a" * 40})
        m = t["metadata"]["sofa"]
        self.assertTrue(w.rebase_baseline(t, ".", m))
        self.assertEqual(m["impl"]["base"], "b" * 40)
        self.assertEqual(m["impl"]["head"], "b" * 40)
        self.assertIn(("reset", "--hard", "origin/main"), calls)

    def test_dirty_fresh_branch_is_not_reset(self):
        from diwan import Refused
        calls = []

        def git(tree, *args):
            calls.append(args)
            if args[:2] == ("-c", "core.sshCommand=ssh -F /dev/null"):
                args = args[2:]
            if args[0] == "rev-parse" and args[-1] == "HEAD":
                return "a" * 40
            if args[0] == "rev-parse" and args[-1] == "origin/main":
                return "b" * 40
            if args[0] == "fetch":
                return ""
            if args[0] == "merge":
                raise Refused("diverged")
            if args[0] == "status":
                return " M tracked.py\n"
            raise AssertionError(args)

        w = worker(git)
        t = task(impl={"base": "a" * 40, "head": "a" * 40})
        m = t["metadata"]["sofa"]
        self.assertFalse(w.rebase_baseline(t, ".", m))
        self.assertFalse(any(c[0] == "reset" for c in calls))


class FakeStore:
    def __init__(self, rows):
        self.rows = rows
        self.updates = []

    def list(self, *, status=None, **kwargs):
        return [r for r in self.rows if status is None or r["status"] == status]

    def update(self, iid, *, metadata=None, add=(), remove=(), set=None, **kwargs):
        row = next(r for r in self.rows if r["id"] == iid)
        if metadata:
            row["metadata"] = metadata
        labels = row.setdefault("labels", [])
        for label in remove:
            if label in labels:
                labels.remove(label)
        for label in add:
            if label not in labels:
                labels.append(label)
        for key, value in (set or {}).items():
            row[key] = value
        self.updates.append((iid, sorted(add), sorted(remove)))
        return row


def parked(iid, reason, impl=None):
    m = {"next_step": "parked", "park_reason": reason,
         "impl": dict({"branch": "sofa/task-" + iid}, **(impl or {}))}
    return {"id": iid, "status": "open", "priority": 2, "updated": "2026-12-15T00:00:00Z",
            "labels": ["sofa:q-failed-work", "sofa:next-implement"],
            "metadata": {"sofa": m}}


class RemediationTests(unittest.TestCase):
    def test_triage_requeues_baseline_and_merge_and_routes_the_rest_to_referee(self):
        store = FakeStore([
            parked("sofa-b", "baseline checks failed: unit tests red"),
            parked("sofa-m", "unresolvable merge conflict with main after 2 round(s): src/sofa/x.py"),
            parked("sofa-r", "Correction limit 4 reached: the guard test(s) tests/sofa/test_x.py are "
                             "protected and outside this task's permitted files (src/sofa/x.py); "
                             "protect-tests must extend them"),
            parked("sofa-op", "referee: already decided", impl={"referee_rounds": 2}),
        ])
        actions = triage_parked(store, ".", limit=10)
        by_id = {a["issue"]: a for a in actions}
        self.assertEqual(by_id["sofa-b"]["action"], "protect-tests")
        self.assertEqual(by_id["sofa-m"]["action"], "merge")
        self.assertEqual(by_id["sofa-r"]["action"], "referee")
        self.assertEqual(by_id["sofa-r"]["kind"], "protected_test_exception")
        self.assertNotIn("sofa-op", by_id)
        rows = {r["id"]: r for r in store.rows}
        self.assertIn("sofa:q-ready-for-implementation", rows["sofa-b"]["labels"])
        self.assertIn("sofa:next-protect-tests", rows["sofa-b"]["labels"])
        self.assertNotIn("sofa:q-failed-work", rows["sofa-b"]["labels"])
        self.assertEqual(rows["sofa-m"]["metadata"]["sofa"]["next_step"], "merge")
        req = rows["sofa-r"]["metadata"]["sofa"]["impl"]["referee_request"]
        self.assertEqual(req["paths"], ["tests/sofa/test_x.py"])
        self.assertEqual(rows["sofa-r"]["metadata"]["sofa"]["next_step"], "referee")
        self.assertTrue(rows["sofa-r"]["metadata"]["sofa"]["impl"]["referee_rounds"])


if __name__ == "__main__":
    unittest.main()
