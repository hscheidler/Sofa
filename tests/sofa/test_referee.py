"""Referee adjudication and automatic parked-task triage."""

import subprocess
import tempfile
import unittest
from pathlib import Path

from sofa.implement import Worker, edit_in_scope, referee_question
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

    def test_production_exception_after_protection_resumes_implement(self):
        # A referee can grant production paths after protect-tests asks for help; protect-tests still
        # cannot edit them, so the continuation must go to implement instead of looping refusals.
        w = worker()
        t = task(touchpoints=["src/sofa/report.py"],
                 impl={"corrections": 0, "last_correction": "missing symbol"})
        m = t["metadata"]["sofa"]
        self._request(m, kind="unprotected_criteria", resume="protect-tests")
        out = {"decision": "allow_exception", "root_cause": "report.py lacks stall_reason",
               "allowed_paths": ["src/sofa/report.py"],
               "instruction": "add stall_reason to src/sofa/report.py"}
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            (tree / "src" / "sofa").mkdir(parents=True)
            (tree / "src" / "sofa" / "report.py").write_text("x = 1\n", encoding="utf-8")
            self.assertEqual(w.apply_model_step(t, m, "referee", out, tree), "implement")
        self.assertIn("src/sofa/report.py", m["touchpoints"])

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

    def test_referee_criteria_amendment_uses_the_definition_shape(self):
        import json
        from sofa.runner import result

        good = {"decision": "retry", "root_cause": "malformed binding",
                "allowed_paths": [], "instruction": "rerun the amended criterion",
                "criteria": [{"id": "c1", "kind": "executable", "artifact": "tests/t.py",
                              "check": "PYTHONPATH=src python -m unittest tests.t.Case.test_c1",
                              "expected": "exit 0"}]}
        parsed = result(json.dumps(good), {"step": "referee", "delivery": True})
        self.assertEqual(parsed["criteria"][0]["kind"], "executable")
        bad = dict(good, criteria=[{"id": "c1", "verdict": "pass", "evidence": "not a definition"}])
        with self.assertRaisesRegex(ValueError, "referee: criteria must be an array of "
                                                 "id/kind/check/expected/artifact"):
            result(json.dumps(bad), {"step": "referee", "delivery": True})

    def test_unprotected_protection_goes_to_referee_before_a_human_gate(self):
        w = worker()
        t = task(touchpoints=["src/sofa/a.py"], impl={"corrections": 0})
        m = t["metadata"]["sofa"]
        out = {"verdict": "unprotected-with-reasons", "guards": [],
               "evidence": "the documented contract needs a production hook not in this task"}
        self.assertEqual(w.apply_model_step(t, m, "protect-tests", out, None), "referee")
        self.assertEqual(m["impl"]["referee_request"]["kind"], "unprotected_criteria")
        self.assertIsNone(w.apply_model_step(t, m, "protect-tests", out, None))
        self.assertIn("process_review", m["impl"])
        self.assertNotIn("decision", m)


class RiskApprovalRefereeTests(unittest.TestCase):
    POLICY = {"owner": "operator", "gate_seconds": 3600,
              "risk": {"low": {"human_gate": "none"}, "medium": {"human_gate": "none"},
                       "high": {"human_gate": "required"}, "extreme": {"human_gate": "required"}},
              "severity": {"minor": {"human_gate": "none"}, "critical": {"human_gate": "required"}}}

    def assessment(self):
        return {"disposition": "assessed", "cost_band": "l", "change_risk": "high",
                "priority": "normal", "severity": "minor", "rollback": "revert commit"}

    def test_release_task_queues_high_risk_for_the_referee_instead_of_the_operator(self):
        from sofa.decisions import release_task
        from sofa.storage import Store
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(tmp)
            created = store.create(title="Risky change", issue_type="task", metadata={"sofa": {
                "schema_version": 1, "origin_run": "run-1", "assessment": self.assessment()}})
            release_task(store, store.issue(created["id"]), "run-1", self.POLICY,
                         "ready-for-implementation")
            task = store.issue(created["id"])
            m = task["metadata"]["sofa"]
            self.assertEqual(m["next_step"], "referee")
            self.assertTrue(m["approval_required"])
            self.assertIn("sofa:q-ready-for-implementation", task["labels"])
            self.assertIn("sofa:next-referee", task["labels"])
            self.assertNotIn("sofa:waiting", task["labels"])
            self.assertNotIn("decision", m)
            request = m["impl"]["referee_request"]
            self.assertEqual(request["kind"], "risk_approval")
            self.assertEqual(request["resume"], "worktree")
            self.assertIn("Approve high risk for Risky change?", request["reason"])

    def test_legacy_waiting_risk_approval_gate_moves_to_referee(self):
        from sofa.decisions import open_decision, route_risk_approvals
        from sofa.planning import persist
        from sofa.storage import Store
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(tmp)
            item = store.create(title="Legacy risky task", issue_type="task", labels=["sofa:step-pending"],
                                metadata={"sofa": {"schema_version": 1, "origin_run": "run-1",
                                                   "assessment": self.assessment(),
                                                   "approval_required": True, "next_step": "worktree"}})
            task = store.issue(item["id"])
            open_decision(store, task, "run-1", "Approve high risk for Legacy risky task? Rollback: revert commit",
                          self.POLICY, "ready-for-implementation", "worktree")
            task["metadata"]["sofa"]["next_step"] = "human-gate"
            persist(store, task, add=["sofa:waiting"])
            gate_id = store.issue(item["id"])["metadata"]["sofa"]["decision"]["id"]
            moved = route_risk_approvals(store)
            self.assertEqual(moved, [{"id": item["id"], "state": "referee", "gates": [gate_id]}])
            after = store.issue(item["id"])
            m = after["metadata"]["sofa"]
            self.assertEqual(m["next_step"], "referee")
            self.assertNotIn("decision", m)
            self.assertIn("sofa:q-ready-for-implementation", after["labels"])
            self.assertIn("sofa:next-referee", after["labels"])
            self.assertNotIn("sofa:waiting", after["labels"])
            self.assertEqual(store.issue(gate_id)["status"], "closed")
            self.assertEqual(m["impl"]["referee_request"]["kind"], "risk_approval")
            self.assertEqual(m["decisions"][-1]["state"], "superseded")

    def test_decisions_tick_routes_legacy_risk_approval_gates(self):
        from sofa.decisions import open_decision, tick
        from sofa.planning import persist
        from sofa.storage import Store
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(tmp)
            item = store.create(title="Legacy tick task", issue_type="task", labels=["sofa:step-pending"],
                                metadata={"sofa": {"schema_version": 1, "origin_run": "run-1",
                                                   "assessment": self.assessment(),
                                                   "approval_required": True, "next_step": "worktree"}})
            task = store.issue(item["id"])
            open_decision(store, task, "run-1", "Approve high risk for Legacy tick task? Rollback: revert commit",
                          self.POLICY, "ready-for-implementation", "worktree")
            task["metadata"]["sofa"]["next_step"] = "human-gate"
            persist(store, task, add=["sofa:waiting"])
            results = tick(store)
            self.assertEqual(results, [{"id": item["id"], "state": "referee",
                                        "gates": [task["metadata"]["sofa"]["decision"]["id"]]}])
            after = store.issue(item["id"])
            self.assertEqual(after["metadata"]["sofa"]["next_step"], "referee")
            self.assertIn("sofa:next-referee", after["labels"])

    def test_referee_allow_exception_clears_risk_approval_without_touching_correction_budget(self):
        w = worker()
        t = task(assessment={"change_risk": "high"}, approval_required=True,
                 impl={"referee_request": {"kind": "risk_approval", "reason": "Approve high risk",
                                           "resume": "worktree", "round": 1}})
        m = t["metadata"]["sofa"]
        out = {"decision": "allow_exception", "root_cause": "scope and rollback are concrete",
               "allowed_paths": [], "instruction": "Proceed with the planned implementation."}
        self.assertEqual(w.apply_model_step(t, m, "referee", out, "."), "worktree")
        self.assertFalse(m["approval_required"])
        self.assertEqual(m["risk_approval"]["decision"], "allow_exception")
        self.assertNotIn("corrections", m["impl"])
        self.assertEqual(m["impl"]["referee_history"][-1]["kind"], "risk_approval")
        self.assertIsNone(m["impl"].get("referee_request"))

    def test_referee_park_for_risk_approval_keeps_worktree_resume_for_the_operator(self):
        w = worker()
        t = task(assessment={"change_risk": "high"}, approval_required=True,
                 impl={"referee_request": {"kind": "risk_approval", "reason": "Approve high risk",
                                           "resume": "worktree", "round": 1}})
        m = t["metadata"]["sofa"]
        out = {"decision": "park", "root_cause": "product owner must choose a migration",
               "allowed_paths": [], "instruction": "Choose whether to migrate existing rows."}
        self.assertEqual(w.apply_model_step(t, m, "referee", out, "."), "human-gate")
        self.assertEqual(m["decision"]["state"], "waiting")
        self.assertEqual(m["decision"]["resume"], "worktree")
        self.assertTrue(m["decision"]["question"].startswith("Referee requests an operator decision"))

    def test_approved_risk_returns_to_worktree_as_the_first_step_without_a_cursor(self):
        w = worker()
        t = task(assessment={"change_risk": "high"}, approval_required=True,
                 impl={"referee_request": {"kind": "risk_approval", "reason": "Approve high risk",
                                           "resume": "worktree", "round": 1}})
        m = t["metadata"]["sofa"]
        updates = []

        class Store:
            def update(self, iid, **changes):
                updates.append(changes)

            def issue(self, iid):
                raise KeyError(iid)

        w.store = Store()
        out = {"decision": "allow_exception", "root_cause": "bounded and reversible",
               "allowed_paths": [], "instruction": "Proceed with implementation."}
        self.assertEqual(w.apply_model_step(t, m, "referee", out, "."), "worktree")
        self.assertEqual(w.project(t, m, "worktree"), "worktree")
        self.assertIn("sofa:q-ready-for-implementation", updates[-1]["add"])
        self.assertNotIn("sofa:next-worktree", updates[-1]["add"])


class ScopeExpansionGlobTests(unittest.TestCase):
    def test_glob_touchpoints_allow_matching_files_and_expand_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            (tree / "src" / "sofa").mkdir(parents=True)
            (tree / "src" / "sofa" / "a.py").write_text("A = 1\n", encoding="utf-8")
            (tree / "src" / "sofa" / "b.py").write_text("B = 2\n", encoding="utf-8")
            allowed = ["src/sofa/*.py (2 files)"]
            self.assertTrue(edit_in_scope("src/sofa/a.py", allowed, tree))
            self.assertFalse(edit_in_scope("docs/readme.md", allowed, tree))
            w = worker()
            m = {"touchpoints": allowed, "source_paths": []}
            sources = w.sources(tree, m)
            self.assertEqual(sorted(sources), ["src/sofa/a.py", "src/sofa/b.py"])


class CorrectionRoutingTests(unittest.TestCase):
    def test_exhausted_correction_budget_goes_to_referee_once(self):
        w = worker()
        t = task(assessment={"change_risk": "low"}, impl={"corrections": 2})
        m = t["metadata"]["sofa"]
        self.assertEqual(w.correct(t, m, "check-build failed: x"), "referee")
        self.assertEqual(m["impl"]["referee_request"]["kind"], "correction_limit")
        self.assertEqual(m["impl"]["referee_rounds"], 1)
        self.assertNotIn("park_reason", m)

    def test_same_referee_question_twice_escalates_process_review_instead_of_task_gate(self):
        created = []

        class ProcessStore:
            def list(self, *, status=None, **kwargs):
                return []

            def create(self, **fields):
                created.append(fields)
                return {"id": "sofa-process-1"}

        w = worker()
        w.store = ProcessStore()
        t = task(assessment={"change_risk": "low"}, impl={"corrections": 2})
        m = t["metadata"]["sofa"]
        self.assertEqual(w.correct(t, m, "check-build failed: x"), "referee")
        m["impl"]["corrections"] = 2
        m["impl"].pop("referee_request", None)
        self.assertIsNone(w.correct(t, m, "check-build failed: x"))
        self.assertNotIn("decision", m)
        self.assertIn("process review requested", m["park_reason"])
        self.assertEqual(m["impl"]["process_review"]["issue"], "sofa-process-1")
        self.assertEqual(len(created), 1)
        self.assertIn("Process review: repeated referee loop", created[0]["title"])
        self.assertIn("sofa:q-internal-issues", created[0]["labels"])
        self.assertIn("Do not make a decision on the original task", created[0]["description"])

    def test_distinct_referee_questions_are_not_capped_by_lifetime_rounds(self):
        w = worker()
        t = task(assessment={"change_risk": "low"},
                 impl={"corrections": 2, "referee_rounds": 2})
        m = t["metadata"]["sofa"]
        self.assertEqual(w.correct(t, m, "README guard conflict with main"), "referee")
        self.assertEqual(m["impl"]["referee_rounds"], 3)
        m["impl"]["corrections"] = 2
        m["impl"].pop("referee_request", None)
        self.assertEqual(w.correct(t, m, "criterion selector uses a space instead of a dot"), "referee")
        self.assertEqual(m["impl"]["referee_rounds"], 4)

    def test_near_identical_referee_question_counts_as_no_progression(self):
        w = worker()
        t = task(impl={}, assessment={"change_risk": "low"})
        m = t["metadata"]["sofa"]
        request = {"kind": "guard_repair_stalled", "reason": "guard proof missing for criterion C4 and C5",
                   "resume": "protect-tests"}
        self.assertTrue(w.request_referee(t, m, request))
        m["impl"].pop("referee_request", None)
        self.assertFalse(w.request_referee(t, m, dict(request, reason="guard proof missing for criterion C4 or C5")))

    def test_referee_exception_can_widen_scope_to_a_glob_and_amend_criteria(self):
        w = worker()
        t = task(touchpoints=["src/sofa/a.py"], impl={"corrections": 3})
        m = t["metadata"]["sofa"]
        m["impl"]["referee_request"] = {"kind": "unverifiable_criteria", "reason": "selector malformed",
                                        "resume": "verify-done", "round": 1}
        m["impl"]["referee_rounds"] = 1
        m["done_criteria"] = [{"id": "c1", "kind": "executable", "artifact": "tests/t.py",
                               "check": "bad selector", "expected": "ok"}]
        out = {"decision": "allow_exception", "root_cause": "selector typo",
               "allowed_paths": ["src/sofa/*.py"], "instruction": "fix the selector and rerun checks",
               "criteria": [{"id": "c1", "kind": "executable", "artifact": "tests/t.py",
                             "check": "PYTHONPATH=src python -m unittest tests.t.Case.test_c1",
                             "expected": "ok"}]}
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            (tree / "src" / "sofa").mkdir(parents=True)
            (tree / "src" / "sofa" / "a.py").write_text("x = 1\n", encoding="utf-8")
            self.assertEqual(w.apply_model_step(t, m, "referee", out, tree), "check-build")
        self.assertIn("src/sofa/*.py", m["touchpoints"])
        self.assertEqual(m["done_criteria"][0]["check"],
                         "PYTHONPATH=src python -m unittest tests.t.Case.test_c1")
        self.assertTrue(m["impl"]["referee_history"][-1]["criteria_changed"])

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
            parked("sofa-process", "process review requested: repeated referee question: same loop"),
            parked("sofa-repeat", "Correction limit 4 reached: same failure",
                   impl={"referee_questions": [referee_question({
                       "kind": "correction_limit", "reason": "Correction limit 4 reached: same failure",
                       "resume": "implement"})]}),
        ])
        actions = triage_parked(store, ".", limit=10)
        by_id = {a["issue"]: a for a in actions}
        self.assertEqual(by_id["sofa-b"]["action"], "protect-tests")
        self.assertEqual(by_id["sofa-m"]["action"], "merge")
        self.assertEqual(by_id["sofa-r"]["action"], "referee")
        self.assertEqual(by_id["sofa-r"]["kind"], "protected_test_exception")
        self.assertNotIn("sofa-op", by_id)
        self.assertNotIn("sofa-process", by_id)
        self.assertNotIn("sofa-repeat", by_id)
        rows = {r["id"]: r for r in store.rows}
        self.assertIn("sofa:q-ready-for-implementation", rows["sofa-b"]["labels"])
        self.assertIn("sofa:next-protect-tests", rows["sofa-b"]["labels"])
        self.assertNotIn("sofa:q-failed-work", rows["sofa-b"]["labels"])
        self.assertEqual(rows["sofa-m"]["metadata"]["sofa"]["next_step"], "merge")
        req = rows["sofa-r"]["metadata"]["sofa"]["impl"]["referee_request"]
        self.assertEqual(req["paths"], ["tests/sofa/test_x.py"])
        self.assertEqual(rows["sofa-r"]["metadata"]["sofa"]["next_step"], "referee")
        self.assertTrue(rows["sofa-r"]["metadata"]["sofa"]["impl"]["referee_rounds"])

    def test_triage_requeues_process_review_park_when_branch_lags_new_main(self):
        # A task parked for process review because of shared-main test failures must retry once
        # after main advances with the shared fix, instead of sitting in failed-work forever.
        def git(repo, *args):
            subprocess.run(["git", "-C", str(repo), *args], check=True,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            git(repo, "init", "-q", "-b", "main")
            git(repo, "config", "user.email", "test@example.com")
            git(repo, "config", "user.name", "Test")
            (repo / "a.txt").write_text("a\n", encoding="utf-8")
            git(repo, "add", "-A")
            git(repo, "commit", "-q", "-m", "base")
            git(repo, "branch", "sofa/task-sofa-process")
            (repo / "a.txt").write_text("main fix\n", encoding="utf-8")
            git(repo, "commit", "-q", "-am", "main fix")
            git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
            item = parked("sofa-process", "process review requested: repeated referee question: "
                                          "shared-main test regression")
            store = FakeStore([item])
            actions = triage_parked(store, repo, limit=10)
            self.assertEqual(actions, [{"issue": "sofa-process", "action": "check-build",
                                        "cause": "stale task branch behind main"}])
            row = store.rows[0]
            self.assertIn("sofa:next-check-build", row["labels"])
            self.assertNotIn("sofa:q-failed-work", row["labels"])
            self.assertEqual(row["metadata"]["sofa"]["next_step"], "check-build")

    def test_triage_requeues_parked_task_whose_branch_lags_main_once_per_main_revision(self):
        def git(repo, *args):
            subprocess.run(["git", "-C", str(repo), *args], check=True,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            git(repo, "init", "-q", "-b", "main")
            git(repo, "config", "user.email", "test@example.com")
            git(repo, "config", "user.name", "Test")
            (repo / "a.txt").write_text("a\n", encoding="utf-8")
            git(repo, "add", "-A")
            git(repo, "commit", "-q", "-m", "base")
            git(repo, "branch", "sofa/task-sofa-stale")
            (repo / "a.txt").write_text("main fix\n", encoding="utf-8")
            git(repo, "commit", "-q", "-am", "main fix")
            git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
            item = parked("sofa-stale", "Correction limit 4 reached: check-build failed: "
                                  "shared-main test regression")
            store = FakeStore([item])
            actions = triage_parked(store, repo, limit=10)
            self.assertEqual(actions, [{"issue": "sofa-stale", "action": "check-build",
                                        "cause": "stale task branch behind main"}])
            row = store.rows[0]
            self.assertIn("sofa:next-check-build", row["labels"])
            self.assertNotIn("sofa:q-failed-work", row["labels"])
            self.assertEqual(row["metadata"]["sofa"]["next_step"], "check-build")
            self.assertTrue(row["metadata"]["sofa"]["remediation"]["stale_main_retry"])
            # Same main revision again: no repeated automatic stale-main requeue loop.
            item["metadata"]["sofa"]["next_step"] = "parked"
            item["labels"] = ["sofa:q-failed-work", "sofa:next-check-build"]
            actions = triage_parked(store, repo, limit=10)
            self.assertNotIn("check-build", [a["action"] for a in actions])


if __name__ == "__main__":
    unittest.main()
