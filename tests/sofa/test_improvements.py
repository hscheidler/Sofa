"""Improvement workflow: file memory, measured value threshold, scanners, fast-tracks and risk audit."""

import json
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from diwan import Refused
from sofa import improvements
from sofa.delivery import DELIVERY_CONTRACTS
from sofa.implement import Worker
from sofa.planning import checked_output, project
from sofa.profile import load_profile
from sofa.runner import answer_schema, result
from sofa.storage import Store


BASE_ASSESSMENT = dict(
    impact="prospective-benefit", likelihood="not-applicable", severity="not-applicable",
    change_risk="low", reversibility="readily-reversible", cost_band="s",
    priority="normal", source_trust="reported-only", evidence_strength="static-reasoning",
    disposition="assessed", value="Requested improvement", basis="One private entry point",
    rollback="Remove the change", scope_changes_cost=False, performance_only=False, measurement=None)


def plan_policy():
    profile, _ = load_profile(name="sofa")
    return {
        "ranks": profile["classification"]["report_ranks"],
        "risk": {
            "low": {"review_perspectives": ["review-behavior", "review-test-evidence"],
                    "reviewers_max": 1, "verify_rounds_max": 2, "human_gate": "none"},
            "medium": {"review_perspectives": ["review-behavior", "review-test-evidence",
                                               "review-error-handling"],
                       "reviewers_max": 2, "verify_rounds_max": 3, "human_gate": "none"},
            "high": {"review_perspectives": ["review-behavior", "review-test-evidence", "review-readability",
                                             "review-error-handling", "review-architecture"],
                     "reviewers_max": 3, "verify_rounds_max": 4, "human_gate": "required"},
        },
        "severity": {"not-applicable": {}, "minor": {"reviewers_max": 1}, "major": {"reviewers_max": 2},
                     "trivial": {"reviewers_max": 1}, "critical": {"reviewers_max": 4}},
        "class_queues": {"defect": "internal-defects", "enhancement": "internal-enhancements",
                         "refactoring": "refactoring", "ktlo": "ktlo", "other": "closed-with-reason"},
        "entry_steps": {"internal-defects": "reproduce", "internal-enhancements": "understand-problem",
                        "refactoring": "classify-indirect", "ktlo": "classify-indirect",
                        "improvement-review": "review-file-memory"},
        "diagnostic_limit": 2,
    }


class FileMemoryTests(unittest.TestCase):
    def test_observations_are_file_scoped_deduplicated_and_removable(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(tmp)
            entry = improvements.record_file_observation(
                store, "src/sofa/runner.py",
                {"id": "obs-1", "location": "src/sofa/runner.py:10", "scenario": "dead branch",
                 "expected": "unreachable branch removed", "observed": "stale condition remains",
                 "severity": "minor"}, source=["sofa-parent"], revision="a" * 40)
            improvements.record_file_observation(
                store, "src/sofa/runner.py",
                {"id": "obs-1", "location": "src/sofa/runner.py:10", "scenario": "duplicate"},
                source=["sofa-parent"], revision="a" * 40)
            self.assertEqual(entry["id"], "obs-1")
            self.assertEqual(entry["path"], "src/sofa/runner.py")
            key = improvements.file_memory_key("src/sofa/runner.py")
            self.assertTrue(key.startswith("source-file--"))
            long_key = improvements.file_memory_key("src/" + "x" * 400 + ".py")
            self.assertLessEqual(len(long_key), 200)
            self.assertEqual(long_key, improvements.file_memory_key("src/" + "x" * 400 + ".py"))
            self.assertIn("obs-1", store.memory(key)["text"])
            self.assertEqual([e["id"] for e in improvements.file_observations(store)], ["obs-1"])
            self.assertEqual([e["id"] for e in improvements.file_observations(store, path="src/sofa/runner.py")],
                             ["obs-1"])
            self.assertEqual(improvements.remove_file_observations(store, key, ["obs-1"]), 1)
            note = store.memory(key)
            self.assertIsNotNone(note)
            self.assertEqual(note["text"], "")
            self.assertIn(key, store.memory_keys())
            self.assertEqual(improvements.remove_file_observations(store, key, ["obs-1"]), 0)

    def test_a_review_finding_lands_in_the_cited_file_memory(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(tmp)
            task = {"id": "sofa-task-1",
                    "metadata": {"sofa": {"impl": {"base": "b" * 40}}}}
            finding = {"location": "src/sofa/planning.py:50-52", "scenario": "unused helper",
                       "expected": "helper removed", "observed": "dead function remains",
                       "severity": "minor", "evidence": "grep shows no callers"}
            observation = improvements.record_review_finding(store, task, finding, key="sig-1")
            self.assertEqual(observation["id"], "sig-1")
            self.assertEqual(observation["path"], "src/sofa/planning.py")
            self.assertEqual(observation["revision"], "b" * 40)
            self.assertEqual(observation["source"], "sofa-task-1")
            stored = improvements.file_observations(store)
            self.assertEqual([e["id"] for e in stored], ["sig-1"])
            # A finding with no source path is not a file observation.
            self.assertIsNone(improvements.record_review_finding(
                store, task, {"location": "unchanged", "scenario": "x"}, key="sig-2"))

    def test_diagnostic_gaps_become_observations_not_forced_tasks(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(tmp)
            gaps = ["no provider field in logs", "unrelated"]
            recorded = improvements.record_diagnostic_gaps(
                store, {"id": "sofa-defect-1"}, gaps, revision="c" * 40)
            self.assertEqual(len(recorded), 2)
            self.assertEqual({e["path"] for e in recorded},
                             {"unreproducible-diagnostics", "unreproducible-diagnostics"})
            self.assertTrue(all("diagnostic-coverage observation" == e["evidence"] for e in recorded))
            self.assertEqual({e["source"] for e in recorded}, {"sofa-defect-1"})


class ValueThresholdTests(unittest.TestCase):
    def test_overhead_baseline_is_measured_from_completed_items(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ledger.db"
            con = sqlite3.connect(path)
            con.executescript(
                "CREATE TABLE runs(id TEXT PRIMARY KEY, item TEXT, state TEXT);"
                "CREATE TABLE requests(id TEXT PRIMARY KEY, run TEXT, state TEXT, cost INTEGER);")
            con.executemany("INSERT INTO runs VALUES(?,?,?)", [
                ("r1", "item-a", "done"), ("r2", "item-b", "done"), ("r3", "item-b", "done"),
                ("r4", "item-failed", "failed")])
            con.executemany("INSERT INTO requests VALUES(?,?,?,?)", [
                ("q1", "r1", "settled", 500_000_000_000),
                ("q2", "r1", "settled", 500_000_000_000),
                ("q3", "r2", "settled", 1_000_000_000_000),
                ("q4", "r2", "not-sent", 0),
                ("q5", "r3", "settled", 1_000_000_000_000),
                ("q6", "r4", "settled", 9_000_000_000_000)])
            con.commit()
            con.close()
            baseline = improvements.overhead_baseline(path)
            self.assertEqual(baseline["basis"], "ledger-median-completed-item")
            self.assertEqual(baseline["sample_items"], 2)
            self.assertEqual(baseline["median_runs"], 1.5)
            self.assertEqual(baseline["median_requests"], 2)
            self.assertAlmostEqual(baseline["median_cost_usd"], 1.5)
            missing = improvements.overhead_baseline(Path(tmp) / "missing.db")
            self.assertEqual(missing["basis"], "no-ledger-sample")


class RiskAuditTests(unittest.TestCase):
    def setUp(self):
        self.policy = {"risk": {
            "low": {"review_perspectives": ["review-behavior", "review-test-evidence"],
                    "reviewers_max": 1},
            "medium": {"review_perspectives": ["review-behavior", "review-test-evidence",
                                               "review-error-handling"], "reviewers_max": 2},
            "high": {"review_perspectives": ["review-behavior", "review-test-evidence",
                                             "review-error-handling", "review-architecture"],
                     "reviewers_max": 3}},
            "severity": {"minor": {"reviewers_max": 2}, "major": {"reviewers_max": 1}}}

    def test_risk_audit_never_downgrades_and_expands_mandatory_perspectives(self):
        assessment = {"change_risk": "low", "severity": "minor"}
        downgraded = improvements.validate_risk_audit(
            self.policy["risk"], self.policy["severity"], assessment,
            {"change_risk": "low", "perspectives": ["review-behavior", "review-test-evidence"],
             "reviewers": 1, "rationale": "local", "evidence": "diff"})
        self.assertEqual(downgraded["change_risk"], "low")
        self.assertFalse(downgraded["raised"])

        high_output = {"change_risk": "high", "perspectives": ["review-behavior", "review-test-evidence"],
                       "reviewers": 2, "rationale": "crosses boundaries", "evidence": "diff"}
        raised = improvements.validate_risk_audit(
            self.policy["risk"], self.policy["severity"], assessment, high_output)
        self.assertEqual(raised["change_risk"], "high")
        self.assertTrue(raised["raised"])
        self.assertEqual(raised["perspectives"],
                         ["review-behavior", "review-test-evidence",
                          "review-error-handling", "review-architecture"])
        self.assertEqual(raised["reviewers"], 2)
        with self.assertRaisesRegex(Refused, "reviewers"):
            improvements.validate_risk_audit(
                self.policy["risk"], self.policy["severity"], assessment,
                {**high_output, "reviewers": 4})

    def test_risk_audit_requires_mandatory_and_allowed_perspectives(self):
        assessment = {"change_risk": "medium", "severity": "minor"}
        with self.assertRaisesRegex(Refused, "mandatory"):
            improvements.validate_risk_audit(
                self.policy["risk"], self.policy["severity"], assessment,
                {"change_risk": "medium", "perspectives": ["review-behavior"],
                 "reviewers": 1, "rationale": "x", "evidence": "y"})
        with self.assertRaisesRegex(Refused, "subset"):
            improvements.validate_risk_audit(
                self.policy["risk"], self.policy["severity"], assessment,
                {"change_risk": "medium",
                 "perspectives": ["review-behavior", "review-test-evidence", "review-architecture"],
                 "reviewers": 1, "rationale": "x", "evidence": "y"})

    def test_review_perspectives_use_the_audited_risk_and_subset(self):
        assessment = {"change_risk": "low", "severity": "minor"}
        audit = {"change_risk": "high", "head": "h1",
                 "perspectives": ["review-behavior", "review-test-evidence",
                                  "review-error-handling", "review-architecture"],
                 "reviewers": 1}
        names, reviewers = improvements.review_perspectives_for(self.policy, assessment, audit)
        self.assertEqual(names, ["review-behavior", "review-test-evidence",
                                 "review-error-handling", "review-architecture"])
        self.assertEqual(reviewers, 1)
        matched = {"change_risk": "medium", "head": "h1",
                   "perspectives": ["review-behavior", "review-test-evidence"],
                   "reviewers": 1}
        medium = {"change_risk": "medium", "severity": "minor"}
        names, reviewers = improvements.review_perspectives_for(self.policy, medium, matched)
        self.assertEqual(names, ["review-behavior", "review-test-evidence"])
        self.assertEqual(reviewers, 1)

    def test_a_stale_audit_does_not_narrow_a_later_head(self):
        from sofa.promote import Promoter
        p = Promoter.__new__(Promoter)
        p.risk = self.policy["risk"]
        p.severity = self.policy["severity"]
        m = {"assessment": {"change_risk": "low", "severity": "minor"},
             "impl": {"risk_audit": {"head": "old", "change_risk": "low",
                                     "perspectives": ["review-behavior", "review-test-evidence"],
                                     "reviewers": 1}}}
        p._review_head = "new"
        names, _reviewers = p.perspectives(m)
        self.assertEqual(names, ["review-behavior", "review-test-evidence"])
        m["assessment"]["change_risk"] = "medium"
        p._review_head = "other-new"
        names, _reviewers = p.perspectives(m)
        # The stale low audit cannot narrow a medium-risk review to the low-risk subset.
        self.assertEqual(names, ["review-behavior", "review-test-evidence", "review-error-handling"])

    def test_risk_audit_context_carries_the_classified_assessment(self):
        from sofa.promote import Promoter
        p = Promoter.__new__(Promoter)
        p.risk = self.policy["risk"]
        p.severity = self.policy["severity"]
        p.tree_of = lambda m: "."
        p.git = lambda *args: "head-sha"
        p.context = lambda task, m, step, tree: {"base": "base-sha"}
        p.finalize = lambda run, out: None
        p.log = lambda *args, **kwargs: None
        p.project_validate = lambda task, m, nxt: nxt
        captured = {}

        def model_turn(task, step, context, **kwargs):
            captured["context"] = context
            captured["step"] = step
            return ({"change_risk": "low",
                     "perspectives": ["review-behavior", "review-test-evidence"],
                     "reviewers": 1, "rationale": "local", "evidence": "diff"}, "run-1")

        p.model_turn = model_turn
        task = {"id": "sofa-task", "metadata": {"sofa": {
            "assessment": {"change_risk": "low", "severity": "minor"}}}}
        self.assertEqual(p.risk_audit(task, task["metadata"]["sofa"]), "adversarial-review")
        self.assertEqual(captured["step"], "risk-audit")
        self.assertEqual(captured["context"]["assessment"]["change_risk"], "low")
        self.assertIn("low", captured["context"]["risk"])

    def test_freeze_delivery_binds_risk_audit_to_the_validation_process(self):
        from sofa import delivery
        processes = {}

        def fake_freeze(settings, capacity, *, process, step, gate_owner):
            processes[step] = process
            return {"routes": [{"provider": "strata", "model": "m", "options": {},
                                "input_usd_per_token": 0, "output_usd_per_token": 0}]}

        with patch("sofa.runner.freeze", side_effect=fake_freeze):
            bundles = delivery.freeze_delivery({}, 1, owner="owner")
        self.assertEqual(set(bundles), set(DELIVERY_CONTRACTS))
        self.assertEqual(processes["risk-audit"], "validate-and-merge")
        self.assertEqual(processes["adversarial-review"], "validate-and-merge")
        self.assertEqual(processes["implement"], "implement")
        self.assertEqual(processes["reproduce"], "internal-defect")


class DriveByTests(unittest.TestCase):
    def test_candidates_are_limited_to_touchpoints_small_observations_and_capped(self):
        entries = [
            {"id": "a", "path": "src/a.py", "severity": "minor", "effort": "small", "lines": 5},
            {"id": "b", "path": "src/a.py", "severity": "major"},
            {"id": "c", "path": "src/b.py", "severity": "minor"},
            {"id": "d", "path": "src/a.py", "severity": "trivial"},
            {"id": "e", "path": "src/a.py", "severity": "minor"},
        ]
        eligible = [e for e in entries if improvements.drive_by_eligible(e, ["src/a.py:4"])]
        self.assertEqual([e["id"] for e in eligible], ["a", "d", "e"])
        class FakeMemory:
            def memory_keys(self):
                return ["source-file--src_a.py"]
            def memory(self, key):
                return {"text": "\n".join(json.dumps(e) for e in entries)}
        candidates = improvements.drive_by_candidates(FakeMemory(), ["src/a.py"], limit=2)
        self.assertEqual([e["id"] for e in candidates], ["a", "d"])

    def test_drive_by_bounds_require_same_touchpoints_and_small_edits(self):
        touchpoints = ["src/a.py"]
        self.assertTrue(improvements.drive_by_within_bounds(
            [{"path": "src/a.py", "old": "x", "new": "y"}], touchpoints))
        self.assertTrue(improvements.drive_by_within_bounds(
            [{"path": "tests/test_new.py", "old": "", "new": "x = 1\n"}], touchpoints))
        self.assertFalse(improvements.drive_by_within_bounds(
            [{"path": "src/other.py", "old": "x", "new": "y"}], touchpoints))
        self.assertFalse(improvements.drive_by_within_bounds(
            [{"path": "src/a.py", "old": "x", "new": "y"}], touchpoints, observation_count=3))
        many = [{"path": "src/a.py", "old": "x", "new": f"v{i}"} for i in range(51)]
        self.assertFalse(improvements.drive_by_within_bounds(many, touchpoints))
        self.assertTrue(improvements.drive_by_within_bounds(many, touchpoints, base_lines=5000))
        multi = [{"path": "src/a.py", "old": "a\nb\nc", "new": "x\ny\nz"}]
        self.assertTrue(improvements.drive_by_within_bounds(multi, touchpoints))
        too_many_lines = [{"path": "src/a.py", "old": "\n".join(f"o{i}" for i in range(51)),
                           "new": "\n".join(f"n{i}" for i in range(51))}]
        self.assertFalse(improvements.drive_by_within_bounds(too_many_lines, touchpoints))

    def test_implement_refuses_a_drive_by_observation_that_was_not_offered(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / ".sofa").mkdir()
            store = Store(repo)
            profile, _ = load_profile()
            worker = Worker(repo, repo, store, None, {
                "model": "implementer", "verifier_model": "verifier", "output": 1000,
                "input_usd_per_token": 0, "output_usd_per_token": 0},
                profile, {}, {}, "stamp", repo / "step.jsonl")
            task = {"id": "sofa-task", "priority": 2, "labels": [],
                    "metadata": {"sofa": {"next_step": "implement",
                                          "touchpoints": ["src/a.py"],
                                          "assessment": dict(BASE_ASSESSMENT),
                                          "impl": {"base": "a" * 40}}}}
            out = {"edits": [{"path": "src/a.py", "old": "x", "new": "y"}],
                   "drive_by": [{"observation": "not-offered",
                                 "edits": [{"path": "src/a.py", "old": "x", "new": "y"}]}]}
            self.assertEqual(worker.apply_model_step(task, task["metadata"]["sofa"], "implement",
                                                    out, repo), "implement")
            self.assertIn("not offered", task["metadata"]["sofa"]["impl"]["last_correction"])
            self.assertFalse((repo / "src/a.py").exists())

    def test_drive_by_answer_field_is_optional_but_validated(self):
        schema = answer_schema({"step": "implement"})
        self.assertIn("drive_by", schema["properties"])
        self.assertNotIn("drive_by", schema["required"])
        bundle = {"step": "implement", "delivery": True}
        text = json.dumps({"edits": [], "drive_by": [{"observation": "o", "edits": []}]})
        with self.assertRaisesRegex(ValueError, "drive_by"):
            result(text, bundle)


class ReviewScannerTests(unittest.TestCase):
    def setUp(self):
        self.policy = plan_policy()

    def test_scanner_output_validation_accepts_disjoint_ids_and_rejects_unknown(self):
        pin = {"step": "review-file-memory", "policy": self.policy}
        item = {"metadata": {"sofa": {}}}
        ctx = {"file_observations": [{"id": "a"}, {"id": "b"}]}
        out = checked_output(pin, item, {
            "promotions": [{"title": "Group", "description": "Fix both", "observations": ["a"]}],
            "stale": ["b"], "evidence": "checked files"}, ctx)
        self.assertEqual(out["promotions"][0]["observations"], ["a"])
        selective = checked_output(pin, item, {
            "promotions": [{"title": "Group", "description": "Fix a", "observations": ["a"]}],
            "stale": [], "evidence": "left b in memory for a later review"}, ctx)
        self.assertEqual(selective["stale"], [])
        with self.assertRaisesRegex(Refused, "unknown observation"):
            checked_output(pin, item, {
                "promotions": [{"title": "Group", "description": "Fix", "observations": ["missing"]}],
                "stale": [], "evidence": "checked files"}, ctx)
        with self.assertRaisesRegex(Refused, "more than once"):
            checked_output(pin, item, {
                "promotions": [{"title": "Group", "description": "Fix", "observations": ["a"]}],
                "stale": ["a"], "evidence": "checked files"}, ctx)

    @unittest.skipUnless(sys.platform.startswith(("linux", "darwin")), "the projection lock is POSIX-only")
    def test_file_memory_scanner_promotes_a_group_and_removes_consumed_observations(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / ".sofa").mkdir()
            store = Store(repo)
            obs1 = improvements.record_file_observation(
                store, "src/sofa/runner.py",
                {"id": "o1", "location": "src/sofa/runner.py:1", "scenario": "dup error handling",
                 "expected": "shared helper", "observed": "copy-pasted"}, source=["p"], revision="r1")
            obs2 = improvements.record_file_observation(
                store, "src/sofa/runner.py",
                {"id": "o2", "location": "src/sofa/runner.py:9", "scenario": "dup error handling again",
                 "expected": "shared helper", "observed": "copy-pasted"}, source=["p"], revision="r1")
            self.assertEqual((obs1["id"], obs2["id"]), ("o1", "o2"))
            store.create(id="sofa-review", title="Scheduled review", description="periodic",
                         issue_type="chore",
                         labels=["sofa:q-improvement-review", "sofa:next-review-file-memory"],
                         metadata={"sofa": {
                             "schema_version": 1,
                             "source": {"path": "internal", "revision": "r1",
                                        "entry_sha256": "x"},
                             "next_step": "review-file-memory",
                             "work_class": "refactoring", "assessment": dict(BASE_ASSESSMENT)}})
            claimed = store.claim_ready("sofa", labels=["sofa:q-improvement-review",
                                                       "sofa:next-review-file-memory"],
                                        step="improvement-review.review-file-memory")
            self.assertEqual(claimed["id"], "sofa-review")
            pin = {"step": "review-file-memory", "queue": "improvement-review",
                   "next": "review-low-value-candidates", "process": "improvement-review",
                   "version": "v1", "policy": self.policy}
            project(store, "sofa-review", "run-1", "sofa", "trace-1", pin, {
                "promotions": [{"title": "Unify runner error handling",
                                "description": "Group o1 and o2: share one error handler in runner.",
                                "observations": ["o1", "o2"]}],
                "stale": [], "evidence": "inspected runner.py at r1"})
            promoted = [r for r in store.list() if (r.get("external_ref") or "").startswith("sofa:file-memory:")]
            self.assertEqual(len(promoted), 1)
            self.assertEqual(promoted[0]["metadata"]["sofa"]["origin"]["observations"], ["o1", "o2"])
            self.assertIn("sofa:q-refactoring", promoted[0]["labels"])
            self.assertEqual(improvements.file_observations(store), [])
            self.assertEqual(store.memory(improvements.file_memory_key("src/sofa/runner.py"))["text"], "")
            parent = store.issue("sofa-review")
            self.assertEqual(parent["metadata"]["sofa"]["next_step"], "review-low-value-candidates")
            self.assertIn("sofa:next-review-low-value-candidates", parent["labels"])

    @unittest.skipUnless(sys.platform.startswith(("linux", "darwin")), "the projection lock is POSIX-only")
    def test_candidate_scanner_groups_and_closes_candidates_and_closes_the_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / ".sofa").mkdir()
            store = Store(repo)
            assessment = dict(BASE_ASSESSMENT)
            store.create(id="sofa-c1", title="Tidy A", description="a", issue_type="chore",
                         labels=["sofa:q-low-value-candidates"],
                         metadata={"sofa": {"work_class": "refactoring", "assessment": assessment}})
            store.create(id="sofa-c2", title="Tidy B", description="b", issue_type="chore",
                         labels=["sofa:q-low-value-candidates"],
                         metadata={"sofa": {"work_class": "refactoring", "assessment": assessment}})
            store.create(id="sofa-review-c", title="Scheduled review", description="periodic",
                         issue_type="chore",
                         labels=["sofa:q-improvement-review", "sofa:next-review-low-value-candidates"],
                         metadata={"sofa": {
                             "schema_version": 1,
                             "source": {"path": "internal", "revision": "r1",
                                        "entry_sha256": "x"},
                             "next_step": "review-low-value-candidates",
                             "work_class": "refactoring", "assessment": assessment}})
            store.claim_ready("sofa", labels=["sofa:q-improvement-review",
                                             "sofa:next-review-low-value-candidates"],
                              step="improvement-review.review-low-value-candidates")
            pin = {"step": "review-low-value-candidates", "queue": "improvement-review",
                   "next": "closed-successful", "process": "improvement-review",
                   "version": "v1", "policy": self.policy}
            project(store, "sofa-review-c", "run-2", "sofa", "trace-2", pin, {
                "groups": [{"title": "Unify duplicate tidy helpers",
                            "description": "Combined benefit from c1 and c2 clears overhead.",
                            "candidates": ["sofa-c1", "sofa-c2"]}],
                "evidence": "both touch the same helper"})
            groups = [r for r in store.list() if (r.get("external_ref") or "").startswith("sofa:candidate-group:")]
            self.assertEqual(len(groups), 1)
            self.assertIn("sofa:q-refactoring", groups[0]["labels"])
            self.assertEqual(groups[0]["metadata"]["sofa"]["origin"]["candidates"], ["sofa-c1", "sofa-c2"])
            self.assertEqual(store.issue("sofa-c1")["status"], "closed")
            self.assertEqual(store.issue("sofa-c2")["status"], "closed")
            parent = store.issue("sofa-review-c")
            self.assertEqual(parent["status"], "closed")
            self.assertEqual(parent["metadata"]["sofa"]["next_step"], "closed")

    @unittest.skipUnless(sys.platform.startswith(("linux", "darwin")), "the projection lock is POSIX-only")
    def test_not_worth_it_classification_parks_in_low_value_candidates(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / ".sofa").mkdir()
            store = Store(repo)
            store.create(id="sofa-nw", title="Tiny clean-up", description="rename local",
                         issue_type="chore",
                         labels=["sofa:q-internal-enhancements", "sofa:next-classify"],
                         metadata={"sofa": {
                             "schema_version": 1,
                             "source": {"path": "internal", "revision": "r1",
                                        "entry_sha256": "x"},
                             "next_step": "classify", "work_class": "enhancement",
                             "assessment": dict(BASE_ASSESSMENT)}})
            store.claim_ready("sofa", labels=["sofa:q-internal-enhancements", "sofa:next-classify"],
                              step="enhancement.classify")
            assessment = dict(BASE_ASSESSMENT, disposition="not-worth-it",
                              value="tiny cosmetic gain", basis="below measured overhead")
            client = {"metadata": {"sofa": {"work_class": "enhancement"}}}
            checked = checked_output({"step": "classify", "policy": self.policy}, client,
                                     {"assessment": assessment}, {})
            pin = {"step": "classify", "queue": "internal-enhancements", "next": "define-done",
                   "process": "enhancement", "version": "v1", "policy": self.policy}
            project(store, "sofa-nw", "run-3", "sofa", "trace-3", pin, checked)
            item = store.issue("sofa-nw")
            self.assertEqual(item["metadata"]["sofa"]["next_step"], "low-value-candidates")
            self.assertIn("sofa:q-low-value-candidates", item["labels"])
            self.assertIn("sofa:next-low-value-candidates", item["labels"])
            self.assertEqual(item["status"], "open")

    @unittest.skipUnless(sys.platform.startswith(("linux", "darwin")), "the projection lock is POSIX-only")
    def test_complete_internal_defect_evidence_fast_tracks_to_a_released_task(self):
        evidence = {"location": "src/sofa/runner.py:42",
                    "test_ref": "tests/sofa/test_runner.py::Tests.test_x",
                    "expected": "value is preserved", "observed": "value is lost",
                    "revision": "a" * 40}
        meta = {"work_class": "defect", "intake_evidence": evidence}
        queue, step = improvements.intake_shortcut(meta, "internal-defects", "reproduce")
        self.assertEqual((queue, step), ("internal-defects", "classify"))
        self.assertEqual(meta["fast_track"]["kind"], "evidence")
        trivial = {"work_class": "defect", "trivial": True}
        self.assertEqual(improvements.intake_shortcut(trivial, "internal-defects", "reproduce"),
                         ("internal-defects", "classify"))
        self.assertEqual(trivial["fast_track"], {"kind": "trivial"})
        with self.assertRaisesRegex(Refused, "invalid intake evidence"):
            improvements.intake_shortcut({"work_class": "defect", "intake_evidence": {"location": "x"}},
                                         "internal-defects", "reproduce")

        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / ".sofa").mkdir()
            store = Store(repo)
            store.create(id="sofa-defect", title="Value lost", description="observed in logs",
                         issue_type="chore",
                         labels=["sofa:q-internal-defects", "sofa:next-classify"],
                         metadata={"sofa": {
                             "schema_version": 1,
                             "source": {"path": "internal", "revision": "a" * 40,
                                        "entry_sha256": "x"},
                             "next_step": "classify", "work_class": "defect",
                             "fast_track": meta["fast_track"],
                             "assessment": dict(BASE_ASSESSMENT)}})
            store.claim_ready("sofa", labels=["sofa:q-internal-defects", "sofa:next-classify"],
                              step="internal-defect.classify")
            assessment = dict(BASE_ASSESSMENT, impact="wrong-result", likelihood="rare",
                              severity="minor", cost_band="s")
            checked = checked_output({"step": "classify", "policy": self.policy},
                                     {"metadata": {"sofa": {"work_class": "defect"}}},
                                     {"assessment": assessment}, {})
            pin = {"step": "classify", "queue": "internal-defects", "next": "define-done",
                   "process": "internal-defect", "version": "v1", "policy": self.policy}
            project(store, "sofa-defect", "run-4", "sofa", "trace-4", pin, checked)
            parent = store.issue("sofa-defect")
            planned = parent["metadata"]["sofa"]["planned_tasks"]
            self.assertEqual(len(planned), 1)
            task = store.issue(planned[0])
            self.assertEqual(task["metadata"]["sofa"]["touchpoints"], ["src/sofa/runner.py"])
            self.assertEqual(len(task["metadata"]["sofa"]["done_criteria"]), 1)
            self.assertEqual(task["metadata"]["sofa"]["done_criteria"][0]["expected"],
                             "value is preserved (observed: value is lost)")
            self.assertIn("sofa:q-ready-for-implementation", task["labels"])
            self.assertEqual(task["metadata"]["sofa"]["next_step"], "worktree")

    @unittest.skipUnless(sys.platform.startswith(("linux", "darwin")), "the projection lock is POSIX-only")
    def test_a_logged_scheduled_review_fires_once_per_interval_window(self):
        profile = {"source": {"path": "internal"},
                   "processes": [{"name": "improvement-review", "in": "improvement-review",
                                  "graph": "review-file-memory -> review-low-value-candidates",
                                  "out": "closed-successful"}],
                   "scheduling": {"triggers": [
                       {"kind": "interval", "every": "30d", "name": "improvement-review",
                        "processes": ["improvement-review"]}]}}
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            (repo / ".sofa").mkdir()
            store = Store(repo)
            previous = os.environ.get("XDG_STATE_HOME")
            os.environ["XDG_STATE_HOME"] = str(Path(tmp) / "state")
            try:
                first = improvements.fire_due_reviews(store, repo, profile, "a" * 40, now=1_000_000.0)
                self.assertEqual(len(first), 1)
                item = store.issue(first[0])
                self.assertIn("sofa:q-improvement-review", item["labels"])
                self.assertIn("sofa:next-review-file-memory", item["labels"])
                self.assertEqual(item["metadata"]["sofa"]["origin"]["kind"], "scheduled-review")
                self.assertEqual(improvements.fire_due_reviews(store, repo, profile, "b" * 40,
                                                               now=1_000_100.0), [])
                second = improvements.fire_due_reviews(store, repo, profile, "b" * 40,
                                                       now=1_000_000.0 + 30 * 86400)
                self.assertEqual(len(second), 1)
                self.assertNotEqual(second[0], first[0])
            finally:
                if previous is None:
                    os.environ.pop("XDG_STATE_HOME", None)
                else:
                    os.environ["XDG_STATE_HOME"] = previous


class SchedulerWiringTests(unittest.TestCase):
    def test_controller_scheduled_review_hook_paces_and_fires(self):
        from sofa.controller import Controller
        controller = Controller.__new__(Controller)
        controller.repo = Path(".")
        controller.reviews_at = 0
        events = []
        with patch("sofa.project_config.load_workflow",
                   return_value=({}, {"profile": "sofa", "processes": ["improvement-review"]}, None)), \
                patch("sofa.profile.load_profile", return_value=({"x": 1}, {})), \
                patch("subprocess.check_output", return_value="a" * 40 + "\n"), \
                patch("sofa.improvements.fire_due_reviews", return_value=["sofa-review"]) as fire, \
                patch("sofa.controller.activity", side_effect=lambda *a, **k: events.append((a, k))):
            controller.maybe_fire_scheduled_reviews(object())
            controller.maybe_fire_scheduled_reviews(object())
        fire.assert_called_once()
        self.assertEqual(fire.call_args.args[3], "a" * 40)
        self.assertIn("review.scheduled", [a[0] for a, _ in events])


if __name__ == "__main__":
    unittest.main()
