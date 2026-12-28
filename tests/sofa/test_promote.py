"""The validate-and-merge worker: perspective selection and the rework/merge/gate projection."""
import hashlib
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

from diwan import Refused
from sofa.promote import (FINDING_KEYS, Promoter, finding_status, merge_refusal_transient, reanchor,
                          refusal_body)

OP = dict(model="deepseek/deepseek-v4.1-flash-1017", verifier_model="z-ai/glm-5.3-flash", output=16384,
          input_usd_per_token=2e-8, output_usd_per_token=2e-7, verifier_input_usd_per_token=4e-8,
          verifier_output_usd_per_token=7.8e-8, owner="vscode", timeout=900)


class FakeStore:
    def __init__(self, issues=None):
        self.calls = []
        self.issues = issues or {}

    def list(self, *args, **kwargs):
        return []

    def create(self, *, title, description, issue_type=None, external_ref=None, labels=None, metadata=None):
        self.calls.append({"op": "create", "title": title, "description": description,
                           "external_ref": external_ref, "metadata": metadata})
        return {"id": "sofa-new", "title": title}

    def link(self, child, parent, link_type=None):
        self.calls.append({"op": "link", "child": child, "parent": parent, "link": link_type})

    def issue(self, iid):
        return self.issues[iid]

    def update(self, item, *, add=(), remove=(), guard=None, set=None, metadata=None, priority=None):
        self.calls.append({"op": "update", "item": item, "add": sorted(add), "remove": sorted(remove),
                           "set": set or {}, "metadata": metadata, "priority": priority})
        return self.issues.get(item, {"id": item})

    def close(self, item, reason=None):
        self.calls.append({"op": "close", "item": item, "reason": reason})
        return {"id": item, "status": "closed"}


def promoter(store=None):
    return Promoter(".", ".", store or FakeStore(), None, OP, {}, {}, {}, "stamp", "x", None)


def item(next_step, labels):
    return {"id": "sofa-1", "labels": labels, "metadata": {"sofa": {"next_step": next_step}}}


class MetadataPatchTests(unittest.TestCase):
    def test_removed_review_map_keys_are_nulled_for_the_rfc_merge(self):
        old_impl = {
            "adversarial_review": {"findings": {"old": {}, "keep": {}}, "open": {"old": {}},
                                   "verdicts": {"gone": "reject"}},
            "review_findings_to_address": {"old": {}},
            "review_responses": {"old": "done"},
            "keep": 1,
        }
        store = FakeStore({"sofa-1": {"id": "sofa-1", "metadata": {"sofa": {"impl": old_impl}}}})
        p = promoter(store)
        t = item("adversarial-review", ["sofa:q-pull-request", "sofa:next-adversarial-review"])
        t["title"], t["description"] = "T", "d"
        m = t["metadata"]["sofa"]
        m["impl"] = {
            "adversarial_review": {"findings": {"keep": {}}, "open": {}, "verdicts": {}},
            "review_findings_to_address": {"new": {}},
            "review_responses": {"new": "done"},
            "keep": 1,
        }
        patch = p.store_metadata(t, m)["sofa"]["impl"]
        self.assertIsNone(patch["adversarial_review"]["findings"]["old"])
        self.assertIn("keep", patch["adversarial_review"]["findings"])
        self.assertIsNone(patch["adversarial_review"]["open"]["old"])
        self.assertIsNone(patch["adversarial_review"]["verdicts"]["gone"])
        self.assertIsNone(patch["review_findings_to_address"]["old"])
        self.assertIn("new", patch["review_findings_to_address"])
        self.assertIsNone(patch["review_responses"]["old"])
        self.assertEqual(patch["keep"], 1)
        # The in-memory clean maps used for report rendering keep no null placeholders.
        self.assertNotIn("old", m["impl"]["adversarial_review"]["findings"])
        self.assertNotIn("old", m["impl"]["review_findings_to_address"])

    def test_a_missing_stored_record_falls_back_to_the_plain_payload(self):
        p = promoter(FakeStore())
        t = item("adversarial-review", ["sofa:q-pull-request"])
        m = t["metadata"]["sofa"]
        payload = p.store_metadata(t, m)
        self.assertEqual(payload["sofa"], m)

    def test_a_store_read_fault_fails_closed_and_logs(self):
        class BrokenStore(FakeStore):
            def issue(self, iid):
                raise RuntimeError("store unreadable")

        events = []
        p = promoter(BrokenStore())
        p.log = lambda event, **kw: events.append(event)
        t = item("adversarial-review", ["sofa:q-pull-request"])
        with self.assertRaises(RuntimeError):
            p.store_metadata(t, t["metadata"]["sofa"])
        self.assertIn("implement.metadata_read_failed", events)

    def test_project_validate_persists_the_patch_with_explicit_nulls(self):
        store = FakeStore({"sofa-1": {"id": "sofa-1",
                                      "metadata": {"sofa": {"impl": {"old": "stale", "keep": 1}}}}})
        p = promoter(store)
        t = item("adversarial-review", ["sofa:q-pull-request", "sofa:next-adversarial-review"])
        m = t["metadata"]["sofa"]
        m["impl"] = {"keep": 1}
        p.project_validate(t, m, "merge")
        payload = [c for c in store.calls if c["op"] == "update"][-1]["metadata"]
        self.assertIsNone(payload["sofa"]["impl"]["old"])
        self.assertEqual(payload["sofa"]["impl"]["keep"], 1)


class RefusalBodyTests(unittest.TestCase):
    def test_a_bytes_error_body_never_reaches_the_json_log(self):
        p = Promoter.__new__(Promoter)
        logged = []
        p.log = lambda event, **kw: logged.append(json.dumps(kw))   # fails if bytes leak into the log
        p.remote = lambda: {"host": "h", "owner": "o", "repo": "r"}
        p.forge_token = lambda: "t"
        p.api = lambda remote: "https://h/api/v1/repos/o/r"
        exc = HTTPError("u", 405, "no", {}, io.BytesIO(b"conflict"))
        with patch("sofa.promote.local_json", side_effect=exc):
            self.assertFalse(p.merge_pull_request({"id": "sofa-1"}, 3))
        self.assertIn("conflict", logged[0])

        class Fake:
            def read(self):
                return b"\xff"
        self.assertEqual(refusal_body(Fake()), "\ufffd")   # decoded, never raw bytes

        class Text:
            def read(self):
                return "already text"
        self.assertEqual(refusal_body(Text()), "already text")


class PerspectiveTests(unittest.TestCase):
    def test_perspectives_come_from_risk_and_severity(self):
        w = promoter()
        self.assertEqual(w.perspectives({"assessment": {"change_risk": "low"}})[0],
                         ["review-behavior", "review-test-evidence"])
        names, reviewers = w.perspectives({"assessment": {"change_risk": "low", "severity": "critical"}})
        self.assertEqual(names, ["review-behavior", "review-test-evidence", "review-architecture",
                                 "review-data-durability"])
        self.assertEqual(reviewers, 1)                      # the low-risk cap
        self.assertEqual(w.perspectives({"assessment": {"change_risk": "medium"}})[1], 2)
        self.assertEqual(w.perspectives({"assessment": {"change_risk": "extreme"}})[1], 4)

    def test_defaults_when_unclassified(self):
        names, reviewers = promoter().perspectives({})
        self.assertEqual(names, ["review-behavior", "review-test-evidence"])
        self.assertEqual(reviewers, 1)


class ProjectionTests(unittest.TestCase):
    def test_lgtm_advances_to_merge(self):
        store = FakeStore()
        t = item("adversarial-review", ["sofa:q-pull-request", "sofa:next-adversarial-review"])
        self.assertEqual(promoter(store).project_validate(t, t["metadata"]["sofa"], "merge"), "merge")
        args = store.calls[-1]
        self.assertIn("sofa:next-merge", args["add"])
        self.assertIn("sofa:next-adversarial-review", args["remove"])  # the stale cursor is removed

    def test_reject_sends_the_task_back_to_implement(self):
        store = FakeStore()
        t = item("adversarial-review", ["sofa:q-pull-request", "sofa:next-adversarial-review"])
        self.assertEqual(promoter(store).project_validate(t, t["metadata"]["sofa"], "implement"), "implement")
        args = store.calls[-1]
        self.assertIn("sofa:q-ready-for-implementation", args["add"])
        self.assertIn("sofa:next-implement", args["add"])
        self.assertEqual(args["priority"], 0)               # urgent rework

    def test_close_item_removes_only_present_labels(self):
        store = FakeStore()
        t = item("merge", ["sofa:task-sofa-1", "sofa:q-pull-request", "sofa:next-merge"])
        promoter(store).close_item(t, t["metadata"]["sofa"], "Merged pull request #9")
        args = store.calls[0]
        self.assertIn("sofa:next-merge", args["remove"])
        self.assertNotIn("sofa:waiting", args["remove"])   # absent, so it is not asked to remove it
        self.assertEqual((store.calls[1]["op"], store.calls[1]["item"]), ("close", "sofa-1"))

    def test_blocked_gates_and_parked_parks(self):
        store = FakeStore()
        t = item("adversarial-review", ["sofa:q-pull-request"])
        self.assertEqual(promoter(store).project_validate(t, t["metadata"]["sofa"], None, gated=True), "human-gate")
        self.assertIn("sofa:waiting", store.calls[-1]["add"])
        t2 = item("adversarial-review", ["sofa:q-pull-request"])
        self.assertEqual(promoter(store).project_validate(t2, t2["metadata"]["sofa"], None, parked=True), "parked")
        self.assertIn("sofa:q-failed-work", store.calls[-1]["add"])

    def test_a_missing_forge_token_parks_with_the_reason_not_a_retry_loop(self):
        store = FakeStore()
        t = item("merge", ["sofa:q-pull-request", "sofa:next-merge"])
        t["metadata"]["sofa"]["impl"] = {"pull_request": {
            "branch": "sofa/task-sofa-1", "opened": False,
            "note": "no forge token (operator.json forge_token_file or SOFA_FORGE_TOKEN)"}}
        self.assertEqual(promoter(store).merge(t, t["metadata"]["sofa"]), "parked")
        self.assertIn("cannot open a pull request", t["metadata"]["sofa"]["park_reason"])
        self.assertIn("sofa:q-failed-work", store.calls[-1]["add"])


def finding(severity, attribution="introduced"):
    return {"attribution": attribution, "location": "l", "scenario": "s", "expected": "e", "observed": "o",
            "evidence": "ev", "impact": "i", "likelihood": "regular", "evidence-strength": "confirmed-by-check",
            "source-trust": "confirmed-in-code", "severity": severity, "disposition": "assessed",
            "owner": "vscode", "fix": "f"}


def report(verdict, findings):
    return {"verdict": verdict, "change_risk": "low", "evidence": "x", "findings": findings}


class DecisionTests(unittest.TestCase):
    def test_no_findings_accepts(self):
        self.assertEqual(promoter().decide({"p": report("LGTM", [])}, ["p"])[0], "accept")

    def test_minor_findings_polish(self):
        decision, in_scope, _out = promoter().decide({"p": report("LGTM", [finding("minor")])}, ["p"])
        self.assertEqual(decision, "polish")
        self.assertTrue(in_scope)                       # the follow-ups stay visible

    def test_pre_existing_findings_are_out_of_scope(self):
        decision, in_scope, out = promoter().decide(
            {"p": report("LGTM", [finding("major", "pre-existing-unrelated")])}, ["p"])
        self.assertEqual(decision, "accept")            # a pre-existing problem does not hold this PR
        self.assertEqual(in_scope, {})
        self.assertEqual(len(out), 1)

    def test_scope_splits_in_scope_from_pre_existing(self):
        decision, in_scope, out = promoter().decide(
            {"p": report("LGTM", [finding("minor"), finding("major", "pre-existing-unrelated")])}, ["p"])
        self.assertEqual(decision, "polish")            # only the in-scope minor drives the route
        self.assertEqual(len(in_scope), 1)
        self.assertEqual(len(out), 1)

    def test_major_findings_rework(self):
        self.assertEqual(promoter().decide({"p": report("LGTM", [finding("major")])}, ["p"])[0], "rework")

    def test_unknown_findings_rework(self):
        self.assertEqual(promoter().decide({"p": report("LGTM", [finding("unknown")])}, ["p"])[0], "rework")

    def test_critical_findings_gate(self):
        self.assertEqual(promoter().decide({"p": report("reject", [finding("critical")])}, ["p"])[0], "gate")

    def test_a_reject_with_minor_findings_reworks_not_polishes(self):
        # Reviewer verdicts are trusted; the delivery contract makes the reviewer return LGTM for minor-only
        # findings and reject only when an open major/critical/unknown finding blocks the change.
        self.assertEqual(promoter().decide({"p": report("reject", [finding("minor")])}, ["p"])[0], "rework")

    def test_a_first_review_never_escalates(self):
        self.assertEqual(Promoter.review_convergence({}, {"a": finding("minor")}), (None, {}))

    def test_a_growing_open_set_escalates(self):
        # Growth escalates only when a newcomer is major, critical or unknown; minor-only growth stays silent.
        previous = {"decision": "rework", "findings": {"a": finding("minor")}}
        reason, _survived = Promoter.review_convergence(previous, {"a": finding("minor"), "b": finding("major")})
        self.assertIn("grew from 1 to 2", reason)
        self.assertIn("new major finding", reason)

    def test_a_minor_only_growth_does_not_escalate(self):
        previous = {"decision": "rework", "findings": {"a": finding("minor")}}
        reason, _survived = Promoter.review_convergence(previous, {"a": finding("minor"), "b": finding("minor")})
        self.assertIsNone(reason)

    def test_a_same_count_worsening_escalates_and_names_the_severity(self):
        # A restated finding that worsened to major escalates even though the open count is unchanged; the
        # gate text reports the worsening rather than a "grew from 1 to 1" growth that never happened.
        previous = {"decision": "rework", "open": {"a": finding("minor")}}
        reason, _survived = Promoter.review_convergence(previous, {"a": finding("major")})
        self.assertIn("worsened", reason)
        self.assertIn("major", reason)

    def test_a_same_count_improvement_does_not_escalate(self):
        previous = {"decision": "rework", "open": {"a": finding("minor")}}
        reason, _survived = Promoter.review_convergence(previous, {"a": finding("trivial")})
        self.assertIsNone(reason)

    def test_an_out_of_vocabulary_newcomer_severity_escalates_instead_of_raising(self):
        # The newcomer side ranks through severity_rank, so a truthy severity outside SEVERITY (a reviewer
        # emitting "high") is ranked worse than unknown and escalates instead of raising ValueError.
        previous = {"decision": "rework", "open": {"a": finding("minor")}}
        reason, _survived = Promoter.review_convergence(previous, {"a": finding("high")})
        self.assertTrue(reason)
        self.assertIn("unknown", reason)

    def test_the_prior_keyword_is_accepted(self):
        # Call site src/sofa/promote.py:148 stays positional; prior= must also be accepted.
        reason, _survived = Promoter.review_convergence(
            prior={"decision": "rework", "findings": {"a": finding("minor")}},
            open_findings={"a": finding("minor")})
        self.assertIsNone(reason)

    def test_an_unaddressed_finding_gets_another_rework_first(self):
        previous = {"decision": "rework", "findings": {"a": finding("minor")}}
        reason, survived = Promoter.review_convergence(previous, {"a": finding("minor")})
        self.assertIsNone(reason)
        self.assertEqual(survived["a"], 1)

    def test_a_finding_that_survives_the_limit_escalates(self):
        previous = {"decision": "rework", "findings": {"a": finding("minor")}, "survived": {"a": 1}}
        reason, _survived = Promoter.review_convergence(previous, {"a": finding("minor")})
        self.assertIn("survived 2 rework rounds", reason)

    def test_a_non_rework_previous_does_not_escalate(self):
        self.assertEqual(Promoter.review_convergence({"decision": "polish", "findings": {"a": finding("minor")}},
                                                     {"a": finding("minor")}), (None, {}))

    def test_polish_is_a_final_pass_not_blocked_by_the_correction_cap(self):
        # Review said LGTM with minor findings; polish fixes them and merges without another review. A task
        # that reached that decision at or over its correction cap still gets the closing edit, never parked.
        p = promoter()
        p.log = lambda event, **kw: None
        captured = {}

        def project_validate(task, m, nxt, **kw):
            captured["next"] = nxt
            captured["parked"] = bool(kw.get("parked"))
            return nxt

        p.project_validate = project_validate
        t = item("adversarial-review", ["sofa:q-pull-request", "sofa:next-adversarial-review"])
        m = t["metadata"]["sofa"]
        m["assessment"] = {"change_risk": "low"}
        m["impl"] = {"corrections": 2, "last_correction": "previous rework",
                     "adversarial_review": {"decision": "polish",
                                            "open": {"a": finding("minor"), "b": finding("trivial")}}}
        self.assertEqual(p.send_to_polish(t, m), "implement")
        self.assertEqual(captured, {"next": "implement", "parked": False})
        self.assertEqual(set(m["impl"]["polish"]), {"a", "b"})
        self.assertEqual(set(m["impl"]["review_findings_to_address"]), {"a", "b"})
        self.assertEqual(m["impl"]["corrections"], 2)       # the final pass is not a correction
        self.assertIsNone(m["impl"]["last_correction"])
        self.assertNotIn("park_reason", m)

    def test_rework_clears_a_prior_polish_with_an_rfc_null(self):
        p = promoter()
        p.log = lambda event, **kw: None
        captured = {}

        def project_validate(task, m, nxt, **kw):
            captured["next"] = nxt
            return nxt

        p.project_validate = project_validate
        t = item("adversarial-review", ["sofa:q-pull-request", "sofa:next-adversarial-review"])
        m = t["metadata"]["sofa"]
        m["impl"] = {"polish": {"a": finding("minor")}, "corrections": 0}
        self.assertEqual(p.send_to_rework(t, m, "review rejected: major x"), "implement")
        self.assertEqual(captured["next"], "implement")
        self.assertIsNone(m["impl"].get("polish"))

    def test_review_report_lists_the_findings_and_decision(self):
        m = {"impl": {"adversarial_review": {"decision": "polish", "reviewers": ["review-behavior"],
                                             "verdicts": {"review-behavior": "LGTM"},
                                             "findings": {"k": finding("minor")}}}}
        text = promoter().review_report(m, "polish")
        self.assertIn("Sofa independent review", text)
        self.assertIn("POLISH", text)
        self.assertIn("minor", text)
        self.assertIn("No new review", text)

    def test_a_reject_carries_the_fix_not_a_signature(self):
        findings = {"deadbeef": {"severity": "major", "location": "sofa/x.py:9", "scenario": "empty input",
                                 "fix": "guard the empty case", "attribution": "introduced"}}
        text = promoter().finding_summary(findings)
        self.assertIn("major", text)
        self.assertIn("sofa/x.py:9", text)
        self.assertIn("guard the empty case", text)     # the fix, for the rework turn
        self.assertNotIn("deadbeef", text)              # not the opaque signature key

    def test_followup_title_uses_the_fix_not_the_location(self):
        w = promoter()
        task = {"id": "sofa-1", "title": "T"}
        self.assertEqual(w.followup_title({"location": "a.py:1", "fix": "Add the missing assertion"}, task),
                         "Add the missing assertion")   # no prefix; the origin is in the body/metadata
        # a finding with no stated fix still gets a readable title, not the bare path
        self.assertIn("a.py:7", w.followup_title({"location": "a.py:7", "fix": "none", "scenario": "none"}, task))

    def test_the_report_pairs_each_followup_with_its_bead_title_and_id(self):
        m = {"impl": {"adversarial_review": {
            "decision": "accept", "findings": {},
            "out_of_scope": {"k": finding("minor", "pre-existing-unrelated")},
            "follow_ups": [{"id": "sofa-z", "title": "Review finding: Add the missing assertion"}]}}}
        text = promoter().review_report(m, "accept")
        self.assertIn("Add the missing assertion", text)
        self.assertIn("sofa-z", text)

    def test_the_report_separates_pre_existing_followups_from_this_change(self):
        m = {"impl": {"adversarial_review": {
            "decision": "accept", "reviewers": ["review-behavior"], "verdicts": {"review-behavior": "LGTM"},
            "findings": {}, "out_of_scope": {"k": finding("minor", "pre-existing-unrelated")},
            "follow_ups": ["sofa-x"]}}}
        text = promoter().review_report(m, "accept")
        self.assertIn("No findings about this change", text)
        self.assertIn("sofa-x", text)                          # the filed bead is named
        self.assertNotIn("No findings were recorded", text)    # not contradictory

    def test_finding_enums_are_normalized(self):
        f = promoter().finding({"attribution": "review-test-evidence", "severity": "banana", "location": "l"})
        self.assertEqual(set(f), set(FINDING_KEYS))          # every required key is present
        self.assertEqual(f["attribution"], "pre-existing-unrelated")
        self.assertEqual(f["severity"], "unknown")

    def test_reject_without_a_finding_becomes_blocked(self):
        self.assertEqual(promoter().decide({"p": report("reject", [])}, ["p"])[0], "gate")
        self.assertEqual(promoter().decide({"p": report("blocked", [])}, ["p"])[0], "gate")


class WorkItemTests(unittest.TestCase):
    def entry(self, *tasks):
        return {"sofa-1": {"id": "sofa-1", "status": "open",
                           "metadata": {"sofa": {"planned_tasks": list(tasks)}}}}

    def test_the_last_task_closes_the_work_item(self):
        store = FakeStore({**self.entry("t1", "t2"),
                           "t1": {"id": "t1", "status": "closed"}, "t2": {"id": "t2", "status": "closed"}})
        self.assertEqual(promoter(store).complete_parent({"id": "t2"}, {"parent": "sofa-1"}), "sofa-1")
        self.assertEqual((store.calls[-1]["op"], store.calls[-1]["item"]), ("close", "sofa-1"))

    def test_an_open_task_keeps_the_work_item_open(self):
        store = FakeStore({**self.entry("t1", "t2"),
                           "t1": {"id": "t1", "status": "closed"}, "t2": {"id": "t2", "status": "open"}})
        self.assertIsNone(promoter(store).complete_parent({"id": "t1"}, {"parent": "sofa-1"}))
        self.assertEqual(store.calls, [])

    def test_an_unplanned_entry_is_left_alone(self):
        store = FakeStore({"sofa-1": {"id": "sofa-1", "status": "open", "metadata": {"sofa": {}}}})
        self.assertIsNone(promoter(store).complete_parent({"id": "t1"}, {"parent": "sofa-1"}))
        self.assertEqual(store.calls, [])


class MergeRefusalTests(unittest.TestCase):
    def test_a_busy_forge_refusal_is_transient_not_a_conflict(self):
        # Codeberg answered HTTP 405 with "Please try again later" while a pull request was momentarily
        # unavailable; treating that as a conflict reworked the implementation for no reason.
        busy = '{"message":"Please try again later","url":"https://codeberg.org/api/swagger"}'
        self.assertTrue(merge_refusal_transient(405, busy))
        self.assertTrue(merge_refusal_transient(502, ""))
        self.assertTrue(merge_refusal_transient(503, "Service Unavailable"))
        self.assertTrue(merge_refusal_transient(429, ""))

    def test_a_genuine_non_mergeable_refusal_is_not_transient(self):
        # A real conflict or a red required check must still route to rework.
        self.assertFalse(merge_refusal_transient(405, '{"message":"Merge conflict"}'))
        self.assertFalse(merge_refusal_transient(423, '{"message":"Not mergeable"}'))
        self.assertFalse(merge_refusal_transient(404, "Not Found"))


class FindingStatusTests(unittest.TestCase):
    def test_an_explicit_status_wins(self):
        self.assertEqual(finding_status({"status": "addressed", "owner": "vscode"}), "addressed")
        self.assertEqual(finding_status({"status": "follow-up", "owner": "vscode"}), "follow-up")
        self.assertEqual(finding_status({"status": "open", "owner": "fix applied in head"}), "open")

    def test_the_owner_markers_derive_a_status_when_the_field_is_absent(self):
        self.assertEqual(finding_status({"owner": "implementer of task X (fix applied in head)"}), "addressed")
        self.assertEqual(finding_status({"owner": "closed by the implementer; closure verified"}), "addressed")
        self.assertEqual(finding_status({"owner": "follow-up item for the gateway owner; not merge-blocking"}),
                         "addressed")
        self.assertEqual(finding_status({"owner": "implementer of task X (implement step)"}), "open")
        self.assertEqual(finding_status({}), "open")

    def test_a_none_status_reads_the_observed_or_fix_text(self):
        # A reviewer that restates a resolved finding can emit `status: none` and carry the resolution in its
        # observed/fix text instead of the owner field. That text must mark the finding addressed, and a
        # marker-free variant must stay open so no unmarked finding is silently dropped.
        resolved = {"status": "none", "owner": "implementer",
                    "observed": "already fixed in head, no further action", "fix": "none"}
        self.assertEqual(finding_status(resolved), "addressed")
        self.assertEqual(finding_status({**resolved, "observed": "still wrong", "fix": "none"}), "open")
        # An absent status reads the same way; an explicit `status: open` wins over any marker text.
        self.assertEqual(finding_status({"observed": "no further action"}), "addressed")
        self.assertEqual(finding_status({"status": "open", "observed": "no further action"}), "open")

    def test_marker_prose_in_the_observed_text_keeps_a_finding_open(self):
        # 73ad5890: only a resolution statement closes an unstatused finding. Prose that describes the defect
        # and happens to contain a marker ("...takes no further action") must not be read as a resolution.
        prose = {"status": "none", "owner": "implementer",
                 "observed": "the except clause swallows the error and takes no further action",
                 "fix": "re-raise the error"}
        self.assertEqual(finding_status(prose), "open")
        self.assertEqual(finding_status({"observed": "no further action needed in this file"}), "addressed")
        self.assertEqual(finding_status({"status": "none", "fix": "applied in the resolver path"}), "addressed")


    def test_a_none_status_uses_the_observed_or_fix_result(self):
        self.assertEqual(finding_status({"status": "none", "owner": "none",
                                          "observed": "Addressed at this head by the guard file.",
                                          "fix": "none"}), "addressed")
        self.assertEqual(finding_status({"status": "none", "owner": "none",
                                          "observed": "No further action: the pin exists at head.",
                                          "fix": "No further action"}), "addressed")
        self.assertEqual(finding_status({"status": "none", "owner": "none",
                                          "observed": "No file exists at head.", "fix": "Add the test"}),
                         "open")


class AddressedFindingTests(unittest.TestCase):
    def test_an_all_addressed_round_accepts_even_with_major_severities(self):
        # LGTM verdicts whose in-scope findings are all already fixed force no rework: the count is not work.
        f = {**finding("major"), "status": "addressed"}
        self.assertEqual(promoter().decide({"p": report("LGTM", [f])}, ["p"])[0], "accept")

    def test_the_owner_text_marks_a_finding_addressed_without_a_status_field(self):
        f = {**finding("major"), "owner": "implementer (fix applied in head)"}
        self.assertEqual(promoter().decide({"p": report("LGTM", [f])}, ["p"])[0], "accept")

    def test_one_open_finding_still_reworks(self):
        f = {**finding("major"), "status": "open"}
        self.assertEqual(promoter().decide({"p": report("LGTM", [f])}, ["p"])[0], "rework")

    def test_an_empty_placeholder_finding_does_not_block_accept(self):
        f = {**{k: "none" for k in FINDING_KEYS}, "attribution": "newly-exposed",
             "severity": "major", "evidence": "some prose without an actionable location or scenario"}
        self.assertEqual(promoter().decide({"p": report("LGTM", [f])}, ["p"])[0], "accept")

    def test_review_convergence_compares_the_open_set_not_all_findings(self):
        # The previous round reported three findings but only one was open; the new open set of two has grown
        # with a major newcomer, so it escalates and the operand stays the previous `open` set.
        previous = {"decision": "rework", "open": {"a": finding("major")},
                    "findings": {"a": finding("major"), "b": finding("minor"), "c": finding("minor")}}
        reason, _ = Promoter.review_convergence(previous, {"a": finding("major"), "b": finding("major")})
        self.assertIn("grew from 1 to 2", reason)

    def test_review_convergence_ignores_minor_only_growth(self):
        previous = {"decision": "rework", "open": {"a": finding("major")}}
        reason, _ = Promoter.review_convergence(previous, {"a": finding("major"), "b": finding("minor")})
        self.assertIsNone(reason)


class FindingCausePreservationTests(unittest.TestCase):
    def test_cause_and_signature_survive_normalization_and_stabilize_the_key(self):
        signature = "a" * 64
        raw = {**finding("major"), "location": "a reworded location",
               "cause": signature, "signature": signature}
        normalized = promoter().finding(raw)
        self.assertEqual(normalized.get("cause"), signature)
        self.assertEqual(normalized.get("signature"), signature)
        decision, in_scope, _ = promoter().decide({"p": report("LGTM", [normalized])}, ["p"])
        self.assertEqual(decision, "rework")
        self.assertEqual(list(in_scope), [signature])


class OperatorMergeApprovalTests(unittest.TestCase):
    def test_review_honors_a_prior_operator_merge_approval(self):
        p = promoter()
        p.perspectives = lambda m: (["p"], 1)
        p.model_turn = lambda task, step, context, **kw: (
            {"verdict": "reject", "change_risk": "low", "evidence": "x",
             "findings": [finding("major")]}, "run")
        p.finalize = lambda run, out: None
        p.tree_of = lambda m: "/wt"
        p.git = lambda tree, *args: "HEAD0"
        p.diff_base = lambda tree, base, head: base or "EMPTY"
        p.log = lambda event, **kw: None
        p.comment = lambda number, body: None
        t = item("adversarial-review", ["sofa:q-pull-request", "sofa:next-adversarial-review"])
        t["title"], t["description"] = "T", "d"
        m = t["metadata"]["sofa"]
        m["impl"] = {"base": "BASE0"}
        m["operator_merge_approved"] = True
        self.assertEqual(p.validate(t), "merge")
        # The overridden reject stays recorded for audit: routing accepts, but the findings remain visible.
        self.assertEqual(m["impl"]["adversarial_review"]["decision"], "accept")
        self.assertTrue(m["impl"]["adversarial_review"]["findings"])


# c1 guard constant: the fresh conflict record writer (src/sofa/promote.py, merge()'s first-conflict
# branch) must write exactly these keys; a key it drops, renames or adds breaks every consumer of the
# record - the resolver turn, the round cap and a resumed run all read named keys.
# c1 guard constant: the exact key set a merge_conflict record must carry through every hand-off.
# The fresh record writer (src/sofa/promote.py, merge()'s first-conflict branch) must write exactly
# these keys; a key it drops, renames or adds breaks every consumer - the resolver turn, the round cap
# and a resumed run all read named keys. The park spread (src/sofa/promote.py merge, the
# CONFLICT_ROUNDS cap at :414) rewrites it, and the resolver turn (resolve_conflict, context
# built at :466-473) reads it into the turn context. A key dropped or added at either side is the
# drift caught below: a park spread replaced by a fresh {"paths": ...} record loses
# base/ours/theirs/round, and a reader-side rename loses the value before the turn sees it. Both
# writers are pinned by the exact set, never by the fields one test happens to read. Which
# criterion each case answers: c2 pins the park writer, c3 pins the resolver hand-off, and c7
# keeps both cases at the exact-set strength so neither can be weakened to the fields it reads.
CONFLICT_RECORD_KEYS = {"paths", "base", "ours", "theirs", "round"}


class MergeConflictTests(unittest.TestCase):
    """Done criteria c1/c2/c5: a conflicted integration is recorded as a machine-readable outcome, the
    resolver turn sees the three-way diff of each conflicted path only, and a resolved conflict re-enters
    review instead of merging. The git fake makes origin/main conflict in src/sofa/x.py while
    src/sofa/y.py changes without a conflict, so the per-path-only rule stays observable."""

    def worker(self, store, log):
        p = promoter(store)
        t = item("merge", ["sofa:q-pull-request", "sofa:next-merge"])
        t["title"], t["description"] = "T", "d"
        t["metadata"]["sofa"]["impl"] = {"pull_request": {"number": 9, "branch": "sofa/task-sofa-1",
                                                          "opened": True}, "base": "BASE0"}
        p.pull_request_state = lambda number: {"merged": False, "state": "open"}
        p.tree_exists = lambda m: True
        p.tree_of = lambda m: "/wt"
        p.comment = lambda number, body: log.setdefault("comments", []).append(body)
        p.log = lambda event, **kw: log.setdefault("logs", []).append(event)
        p.git = self.fake_git(log)
        return p, t

    @staticmethod
    def fake_git(log):
        def git(tree, *args):
            a = [str(x) for x in args]
            log.setdefault("git", []).append(a)
            if "fetch" in a:
                return ""
            if "--abort" in a:
                return ""
            if a[0] == "merge" or (a[0] == "-c" and "merge" in a[1:]):
                if log.get("committed_resolution") or ("-X" in a and "ours" in a):
                    return ""                                # main merges cleanly after the resolution commit
                raise Refused("CONFLICT (content): Merge conflict in src/sofa/x.py")
            if a[0].startswith("diff"):
                if "--diff-filter=U" in a:
                    return "src/sofa/x.py\n"                    # only the conflicted file
                if "--" in a:                                   # per-path diff: revisions, then the path
                    i = a.index("--")
                    tags = " ".join("REV:%s" % r for r in a[:i] if r in ("BASE0", "OURS0", "THEIRS0"))
                    paths = [q for q in a[i + 1:] if not q.startswith("-")]
                    return ((tags + " ") if tags else "") + " ".join("DIFF(%s)" % q for q in paths)
                return "src/sofa/x.py\nsrc/sofa/y.py\n"         # an unfiltered listing names y.py too
            if a[0] == "rev-parse":
                return "OURS0" if a[-1] == "HEAD" else "THEIRS0"
            if a[0] == "merge-base":
                return "BASE0"
            if "commit" in a:
                return "RESOLVED1"
            return "SHA0"
        return git

    @staticmethod
    def refused_probe_git(log):
        """A trial-merge fake whose origin/main conflicts in src/sofa/x.py."""
        def git(tree, *args):
            a = [str(x) for x in args]
            log.setdefault("git", []).append(a)
            if "fetch" in a:
                return ""
            if a[0] == "merge" or (a[0] == "-c" and "merge" in a[1:]):
                raise Refused("CONFLICT (content): Merge conflict in src/sofa/x.py")
            if a[0].startswith("diff") and "--diff-filter=U" in a:
                return "src/sofa/x.py\n"
            if a[0] == "rev-parse":
                return "OURS0" if a[-1] == "HEAD" else "THEIRS0"
            if a[0] == "merge-base":
                return "BASE0"
            return "SHA0"
        return git

    def conflicted(self, store, log):
        """merge() against the fake git: the conflict is recorded and the task waits at the resolver turn."""
        p, t = self.worker(store, log)
        p.merge(t, t["metadata"]["sofa"])
        return p, t, t["metadata"]["sofa"]

    def test_conflict_is_recorded_as_machine_readable_outcome(self):
        # c1: the conflict becomes machine-readable state, never a park. The current park-on-conflict code
        # fails this case today, which is the proof that the guard catches the named wrong change.
        store, log = FakeStore(), {}
        p, t = self.worker(store, log)
        m = t["metadata"]["sofa"]
        p.integrate_main = lambda tree: (False, ["src/sofa/x.py"])
        result = p.merge(t, m)
        self.assertNotEqual(result, "parked")
        self.assertNotEqual(m["next_step"], "merge")
        self.assertNotIn("park_reason", m)
        self.assertEqual(m["impl"]["merge_conflict"]["paths"], ["src/sofa/x.py"])
        self.assertIn("src/sofa/x.py", log["comments"][0])       # the pull request is told, with the paths

    def test_resolved_conflict_reenters_risk_audit_not_merge(self):
        # c2: a resolved conflict is applied, committed, re-checked, pushed and re-reviewed — never
        # forge-merged or closed behind the reviewers' backs. Also pins integrate_main's capture: base is
        # the merge-base, ours is HEAD, theirs is origin/main.
        store, log = FakeStore(), {}
        p, t, m = self.conflicted(store, log)
        mc = m["impl"]["merge_conflict"]
        self.assertEqual(mc["paths"], ["src/sofa/x.py"])
        self.assertEqual((mc["base"], mc["ours"], mc["theirs"]), ("BASE0", "OURS0", "THEIRS0"))
        self.assertEqual(mc["round"], 1)
        turns, writes, checks, pushed, closed, forged = [], [], [], [], [], []

        def model_turn(task, step, context, **kw):
            turns.append((step, context))
            return {"outcome": "resolved", "edits": [{"path": "src/sofa/x.py", "old": "ours",
                                                      "new": "theirs"}], "note": "took theirs"}, "run-1"

        p.model_turn = model_turn
        p.finalize = lambda run, out: None
        p.write = lambda *a, **kw: writes.append(a)
        p.run_checks = lambda tree: checks.append(tree) or {"passed": True}
        p.test_inventory = lambda tree: ["tests.sofa.test_x.FreshCase"]
        p.test_inventory_revision = lambda tree: "RESOLVED1"
        p.push_branch = lambda tree, im: pushed.append(im["impl"]["branch"])
        p.close_item = lambda *a, **kw: closed.append(a)
        p.merge_pull_request = lambda *a, **kw: forged.append(a)
        self.assertEqual(p.validate(t), "risk-audit")
        self.assertEqual(len(turns), 1)                              # exactly one resolver turn
        self.assertEqual(len(writes), 1)                             # its edits were applied
        # Pin the call shape Worker.write actually takes: (tree, [edits]). A per-path (tree, path, old, new)
        # call is the old per-file signature and raised TypeError at runtime, killing the resolver on its
        # first write while the stubbed write(*a) kept every test green.
        self.assertEqual(len(writes[0]), 2)
        self.assertEqual([e["path"] for e in writes[0][1]], ["src/sofa/x.py"])
        self.assertTrue(any("commit" in a for a in log["git"]))      # ...and committed
        # The real merge with main is completed after the resolution commit so checks/review see main's
        # non-conflicting files instead of failing on modules main introduced.
        merges = [a for a in log["git"] if "merge" in a]
        self.assertGreaterEqual(len(merges), 2)
        self.assertEqual(len(checks), 1)                             # the project checks re-ran
        self.assertEqual(pushed, ["sofa/task-sofa-1"])               # HEAD:refs/heads/sofa/task-sofa-1
        self.assertEqual(closed, [])                                 # never closed, never forge-merged:
        self.assertEqual(forged, [])                                 # the resolution is re-reviewed first
        # The resolved head's inventory is refreshed so review does not compare an old count to new
        # discovery and reject the same stale measurement again.
        self.assertEqual(m["impl"]["test_inventory"], ["tests.sofa.test_x.FreshCase"])
        self.assertEqual(m["impl"]["test_inventory_revision"], "RESOLVED1")
        labels = store.calls[-1]["add"]
        self.assertIn("sofa:next-risk-audit", labels)
        self.assertIn("sofa:q-pull-request", labels)

    def test_resolution_merge_retries_with_ours_and_never_drops_main_changes(self):
        # A remaining conflict on a recorded path must be resolved with `-X ours`, which keeps main's
        # non-conflicting changes in that same file. Replacing the whole file with our version dropped them
        # (observed: main's lru_cache decorator/forge body vanished while their imports stayed, failing lint).
        log = {}
        p = promoter(FakeStore())
        p.log = lambda event, **kw: log.setdefault("logs", []).append(event)
        p.git = self.fake_git(log)
        head = p.merge_main_after_resolution("/wt", ["src/sofa/x.py"])
        self.assertEqual(head, "OURS0")
        origin_merges = [a for a in log["git"] if "merge" in a and "origin/main" in a]
        self.assertEqual(len(origin_merges), 2)
        self.assertIn("-X", origin_merges[1])
        self.assertIn("ours", origin_merges[1])
        self.assertTrue(any(a[:2] == ["merge", "--abort"] for a in log["git"]))
        self.assertFalse(any(a[:2] == ["checkout", "HEAD"] for a in log["git"]))

    def test_resolution_checks_failure_routes_to_implement_without_charging_corrections(self):
        store, log = FakeStore(), {}
        p, t, m = self.conflicted(store, log)
        m["impl"]["corrections"] = 1
        p.model_turn = lambda task, step, context, **kw: (
            {"outcome": "resolved", "edits": [{"path": "src/sofa/x.py", "old": "ours", "new": "theirs"}]},
            "run-1")
        p.finalize = lambda run, out: None
        p.write = lambda *a, **kw: None
        p.run_checks = lambda tree: {"passed": False, "checks": [
            {"name": "lint", "passed": False, "diagnostics": ["F401 unused import"]}]}
        p.cleanup = lambda *a, **kw: self.fail("conflict check failure must not discard the worktree")
        p.push_branch = lambda *a, **kw: self.fail("failing resolution must not push")
        self.assertEqual(p.validate(t), "implement")
        self.assertEqual(m["next_step"], "implement")
        self.assertEqual(m["impl"]["corrections"], 1)
        self.assertIn("checks failed after resolving the conflict", m["impl"]["last_correction"])
        self.assertNotIn("park_reason", m)
        self.assertIn("implement.merge_conflict_checks_failed", log["logs"])
        self.assertIn("sofa:q-ready-for-implementation", store.calls[-1]["add"])

    def test_resolver_turn_gets_the_three_way_diff_per_conflicted_path_only(self):
        # c5: the resolver context carries one base/ours/theirs diff per recorded conflicted path — the
        # revisions passed as separate git args so each side is identifiable — no diff for a path that did
        # not conflict, and both outcomes ('resolved', 'rework') named for the turn.
        store, log = FakeStore(), {}
        p, t, m = self.conflicted(store, log)
        turns = []

        def model_turn(task, step, context, **kw):
            turns.append((step, context))
            return {"outcome": "resolved", "edits": [], "note": "ok"}, "run-1"

        p.model_turn = model_turn
        p.finalize = lambda run, out: None
        p.write = lambda *a, **kw: None
        p.run_checks = lambda tree: {"passed": True}
        p.push_branch = lambda tree, im: None
        p.close_item = lambda *a, **kw: None
        p.merge_pull_request = lambda *a, **kw: True
        self.assertEqual(p.validate(t), "risk-audit")
        step, ctx = turns[0]
        self.assertEqual(step, "merge-conflict")
        text = json.dumps(ctx, default=str)
        self.assertEqual(text.count("DIFF(src/sofa/x.py)"), 3)   # base, ours and theirs: one diff per side
        for rev in ("BASE0", "OURS0", "THEIRS0"):
            self.assertIn("REV:" + rev, text)
        self.assertNotIn("src/sofa/y.py", text)                  # non-conflicted paths stay out
        self.assertIn("resolved", text)                          # the outcome contract is named
        self.assertIn("rework", text)

    def test_a_conflict_after_an_operator_approved_gate_returns_to_merge(self):
        store, log = FakeStore(), {}
        p, t, m = self.conflicted(store, log)
        m["impl"]["adversarial_review"] = {"decision": "gate"}
        m["decision"] = {"id": "g1", "state": "approved", "resume": "merge", "queue": "pull-request"}
        p.model_turn = lambda task, step, context, **kw: (
            {"outcome": "resolved", "edits": [], "note": "ok"}, "run-1")
        p.finalize = lambda run, out: None
        p.run_checks = lambda tree: {"passed": True}
        p.push_branch = lambda tree, im: None
        self.assertEqual(p.validate(t), "merge")
        self.assertEqual(m["next_step"], "merge")
        self.assertIn("implement.merge_conflict_approved_gate", log["logs"])

    def test_a_first_conflict_round_reaches_the_resolver(self):
        # Under the cap the conflict is not a park: round increments and the resolver turn is the next step.
        store, log = FakeStore(), {}
        p, t = self.worker(store, log)
        m = t["metadata"]["sofa"]
        p.integrate_main = lambda tree: (False, ["src/sofa/x.py"])
        self.assertEqual(p.merge(t, m), "merge-conflict")
        self.assertEqual(m["impl"]["merge_conflict"]["round"], 1)
        self.assertNotIn("park_reason", m)

    def test_first_conflict_writes_the_exact_record_key_set(self):
        # c1: the fresh record writer (src/sofa/promote.py) must write exactly
        # {"paths", "base", "ours", "theirs", "round"}. A writer that drops, renames or adds a
        # key fails here; every pre-existing case only reads individual keys, so an extra key
        # kept the whole class green before this guard existed.
        store, log = FakeStore(), {}
        p, t = self.worker(store, log)
        m = t["metadata"]["sofa"]
        p.integrate_main = lambda tree: (False, ["src/sofa/x.py"])
        self.assertEqual(p.merge(t, m), "merge-conflict")
        record = m["impl"]["merge_conflict"]
        self.assertEqual(set(record), CONFLICT_RECORD_KEYS)
        self.assertEqual(record["paths"], ["src/sofa/x.py"])
        self.assertEqual(record["round"], 1)

    def test_a_repeated_conflict_parks_at_the_round_cap(self):
        # The cap is the mechanical stop the removed park-on-conflict provided: a conflict that survived the
        # resolver's rounds parks with the reason, keeping the record, instead of cycling merge/review forever.
        store, log = FakeStore(), {}
        p, t = self.worker(store, log)
        m = t["metadata"]["sofa"]
        m["impl"]["merge_conflict"] = {"paths": ["src/sofa/x.py"], "base": "BASE0", "ours": "OURS0",
                                       "theirs": "THEIRS0", "round": 2}
        p.integrate_main = lambda tree: (False, ["src/sofa/x.py"])
        self.assertEqual(p.merge(t, m), "parked")
        mc = m["impl"]["merge_conflict"]
        self.assertEqual(mc["round"], 2)                       # capped, not incremented again
        # c2: the cap spread copies the prior record, so the seeded three-way values survive the park.
        # A mutant spread carrying "base": None fails on the base line below (None vs 'BASE0').
        self.assertEqual(mc["base"], "BASE0")
        self.assertEqual(mc["ours"], "OURS0")
        self.assertEqual(mc["theirs"], "THEIRS0")
        self.assertIn("merge conflict", m["park_reason"])
        self.assertIn("src/sofa/x.py", m["park_reason"])
        self.assertIn("sofa:q-failed-work", store.calls[-1]["add"])

    def test_park_rewrite_keeps_the_exact_record_key_set(self):
        # c2. Writer pinned: the park spread at src/sofa/promote.py (round cap). Drift caught: the
        # spread replaced by a fresh {"paths": ...} record, dropping base/ours/theirs/round, so the
        # parked record no longer tells what conflicted. The exact key set is asserted, not just the
        # fields the park test reads, because a dropped base/ours/theirs parks green today.
        store, log = FakeStore(), {}
        p, t = self.worker(store, log)
        m = t["metadata"]["sofa"]
        m["impl"]["merge_conflict"] = {"paths": ["src/sofa/x.py"], "base": "BASE0", "ours": "OURS0",
                                       "theirs": "THEIRS0", "round": 2}
        p.integrate_main = lambda tree: (False, ["src/sofa/x.py"])
        self.assertEqual(p.merge(t, m), "parked")
        mc = m["impl"]["merge_conflict"]
        self.assertEqual(set(mc), CONFLICT_RECORD_KEYS)
        self.assertEqual(mc["round"], 2)                       # capped, not incremented again
        # c2: the park spread copies the prior record, so the seeded three-way values survive the cap.
        # A mutant spread carrying "base": None fails on the base line below (None vs 'BASE0').
        self.assertEqual(mc["base"], "BASE0")
        self.assertEqual(mc["ours"], "OURS0")
        self.assertEqual(mc["theirs"], "THEIRS0")
        self.assertEqual(mc["paths"], ["src/sofa/x.py"])
        self.assertIn("merge conflict", m["park_reason"])

    def test_resolver_turn_receives_the_exact_record_key_set(self):
        # c3. Reader pinned: resolve_conflict (src/sofa/promote.py) turning the recorded record into
        # the resolver turn's context. Drift caught: a record key lost or read under a drifted name
        # before the hand-off, so the turn no longer sees the same 5-key record it reconciles from.
        store, log = FakeStore(), {}
        p, t, m = self.conflicted(store, log)
        turns = []

        def model_turn(task, step, context, **kw):
            turns.append((step, context))
            return {"outcome": "resolved", "edits": [], "note": "ok"}, "run-1"

        p.model_turn = model_turn
        p.finalize = lambda run, out: None
        p.write = lambda *a, **kw: None
        p.run_checks = lambda tree: {"passed": True}
        p.push_branch = lambda tree, im: None
        p.close_item = lambda *a, **kw: None
        p.merge_pull_request = lambda *a, **kw: True
        self.assertEqual(p.validate(t), "risk-audit")
        mc = m["impl"]["merge_conflict"]
        self.assertEqual(set(mc), CONFLICT_RECORD_KEYS,
                         "the record survives the hand-off")   # same 5-key record after the hand-off
        _step, ctx = turns[0]
        for key in ("base", "ours", "theirs", "round", "conflicts"):
            self.assertIn(key, ctx)                             # every record key reaches the turn
        self.assertEqual(ctx["base"], mc["base"])
        self.assertEqual(ctx["ours"], mc["ours"])
        self.assertEqual(ctx["theirs"], mc["theirs"])
        self.assertEqual(ctx["round"], mc["round"])
        self.assertEqual(ctx["conflicts"], mc["paths"])

    def test_the_key_set_cases_assert_the_exact_set_not_a_weaker_read(self):
        # c7. Meta-guard over the two key-set cases: each must still assert the exact record
        # key set, never a weaker subset read. A case weakened to the fields it happens to
        # check stops guarding the writer or the reader hand-off; this goes red on that.
        import inspect
        # The needle keeps the `self.` receiver: the lines matched are stripped statements, so an
        # assertEqual-only needle never matched an executed call and this guard went red on both
        # cases it protects (the defect this rework fixes). It still stops before the closing
        # paren, so the resolver case's message argument on the next line does not weaken the match.
        needle = "self.assertEqual(set(mc), CONFLICT_RECORD_KEYS"
        for name in ("test_park_rewrite_keeps_the_exact_record_key_set",
                     "test_resolver_turn_receives_the_exact_record_key_set"):
            src = inspect.getsource(getattr(MergeConflictTests, name))
            # Comment-only lines are dropped before matching. inspect.getsource returns comments verbatim, so a
            # case that comments out its exact-set call still carried the needle as text and this guard stayed
            # green: the drift caught is a case weakened by commenting the assertion, not only by replacing it.
            # The needle stops before the closing paren so one needle pins both cases: the resolver case passes a
            # message argument on the following line, while a bare call and a commented-out call are told apart.
            executed = [line.strip() for line in src.splitlines()
                        if line.strip() and not line.strip().startswith("#")]
            self.assertTrue(any(line.startswith(needle) for line in executed),
                            "%s no longer executes the exact-set assertion" % name)

    def test_main_moving_without_conflicted_path_change_keeps_the_round_cap(self):
        store, log = FakeStore(), {}
        p, t = self.worker(store, log)
        m = t["metadata"]["sofa"]
        m["impl"]["merge_conflict"] = {"paths": ["src/sofa/x.py"], "base": "BASE0", "ours": "OURS0",
                                       "theirs": "THEIRS0", "round": 2}
        p.integrate_main = lambda tree: (False, ["src/sofa/x.py"])
        base_git = p.git

        def git(tree, *args):
            a = [str(x) for x in args]
            if a[0] == "rev-parse" and a[-1] == "origin/main":
                return "THEIRS1"                         # main moved (a store commit)
            if a[0] == "diff" and "THEIRS0" in a and "THEIRS1" in a:
                return ""                                # but the conflicted path did not change
            return base_git(tree, *args)

        p.git = git
        self.assertEqual(p.merge(t, m), "parked")
        self.assertEqual(m["impl"]["merge_conflict"]["round"], 2)

    def test_main_moving_a_conflicted_path_grants_one_fresh_resolution_round(self):
        store, log = FakeStore(), {}
        p, t = self.worker(store, log)
        m = t["metadata"]["sofa"]
        m["impl"]["merge_conflict"] = {"paths": ["src/sofa/x.py"], "base": "BASE0", "ours": "OURS0",
                                       "theirs": "THEIRS0", "round": 2}
        p.integrate_main = lambda tree: (False, ["src/sofa/x.py"])
        base_git = p.git

        def git(tree, *args):
            a = [str(x) for x in args]
            if a[0] == "rev-parse" and a[-1] == "origin/main":
                return "THEIRS1"
            if a[0] == "diff" and "THEIRS0" in a and "THEIRS1" in a:
                return "src/sofa/x.py\n"
            return base_git(tree, *args)

        p.git = git
        self.assertEqual(p.merge(t, m), "merge-conflict")
        self.assertEqual(m["impl"]["merge_conflict"]["round"], 1)
        self.assertEqual(m["impl"]["merge_conflict"]["theirs"], "THEIRS1")

    def test_unresolvable_conflict_preserves_branch_and_retries_without_correction(self):
        # An unresolvable turn is integration mechanics, not a bad implementation: the branch is kept (no
        # reset, no push), no implementation correction is charged, and the same task returns to merge for
        # the next conflict round with this attempt recorded in history for the next resolver turn.
        store, log = FakeStore(), {}
        p, t, m = self.conflicted(store, log)
        turns = []

        def model_turn(task, step, context, **kw):
            turns.append((step, context))
            return {"outcome": "unresolvable",
                    "reason": "conflicting hunks in src/sofa/x.py cannot be reconciled here"}, "run-2"

        p.model_turn = model_turn
        p.finalize = lambda run, out: None
        pushed = []
        p.run_checks = lambda tree: {"passed": True}
        p.push_branch = lambda tree, im: pushed.append(im["impl"]["branch"])
        p.close_item = lambda *a, **kw: None
        p.merge_pull_request = lambda *a, **kw: True
        self.assertEqual(p.validate(t), "merge")
        self.assertEqual(m["next_step"], "merge")
        self.assertEqual(len(turns), 1)                              # exactly one resolver turn
        self.assertEqual(turns[0][0], "merge-conflict")
        self.assertEqual(turns[0][1]["outcomes"], ["resolved", "rework", "unresolvable"])
        self.assertIn("unresolvable", turns[0][1]["contract"])
        self.assertIn("kept and retried after corrections", turns[0][1]["contract"])
        self.assertIn("branch is kept", turns[0][1]["contract"])
        self.assertIn("never reset", turns[0][1]["contract"])
        self.assertIn("contents", turns[0][1])
        self.assertEqual(turns[0][1]["previous_attempts"], [])
        mc = m["impl"]["merge_conflict"]
        self.assertEqual(set(mc), CONFLICT_RECORD_KEYS)
        self.assertEqual(mc["paths"], ["src/sofa/x.py"])
        self.assertEqual(mc["round"], 1)
        self.assertNotIn("outcome", mc)
        self.assertFalse(any("--hard" in a for a in log["git"]))
        self.assertEqual(m["impl"].get("corrections", 0), 0)        # no implementation correction charged
        self.assertEqual(pushed, [])                                 # nothing pushed
        self.assertFalse(any("push" in a for a in log["git"]))       # never touches main refs
        history = m["impl"]["merge_conflict_history"]
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["outcome"], "unresolvable")
        self.assertEqual(history[0]["reason"],
                         "conflicting hunks in src/sofa/x.py cannot be reconciled here")
        self.assertEqual(history[0]["head"], "OURS0")
        self.assertEqual(history[0]["theirs"], "THEIRS0")
        self.assertEqual(history[0]["paths"], ["src/sofa/x.py"])
        # The isolation promise covers the whole flow, not the last call: no other item is ever written.
        self.assertTrue(store.calls)
        self.assertTrue(all(c.get("item") == "sofa-1" for c in store.calls), store.calls)
        args = store.calls[-1]
        self.assertIn("sofa:q-pull-request", args["add"])
        self.assertIn("sofa:next-merge", args["add"])

    def test_repeated_unresolvable_parks_after_round_two_with_history_but_no_correction(self):
        # Round 2 sees the prior attempt's reason/head/paths; an identical unresolvable answer repeats the
        # same failure and escalates immediately to a park with the branch and exact conflict record kept.
        store, log = FakeStore(), {}
        p, t, m = self.conflicted(store, log)
        seen = []

        def model_turn(task, step, context, **kw):
            seen.append(context)
            return {"outcome": "unresolvable", "reason": "same conflicting hunks"}, "run-2"

        p.model_turn = model_turn
        p.finalize = lambda run, out: None
        self.assertEqual(p.validate(t), "merge")
        p.integrate_main = lambda tree: (False, ["src/sofa/x.py"])
        self.assertEqual(p.merge(t, m), "merge-conflict")
        self.assertEqual(m["impl"]["merge_conflict"]["round"], 2)
        self.assertEqual(p.validate(t), "parked")
        self.assertEqual(m["next_step"], "parked")
        self.assertIn("unresolvable merge conflict with main after 2 round(s)", m["park_reason"])
        self.assertIn("src/sofa/x.py", m["park_reason"])
        self.assertEqual(len(seen), 2)
        self.assertEqual(seen[1]["previous_attempts"][0]["reason"], "same conflicting hunks")
        self.assertEqual(seen[1]["previous_attempts"][0]["paths"], ["src/sofa/x.py"])
        self.assertEqual(seen[1]["previous_attempts"][0]["head"], "OURS0")
        self.assertEqual(m["impl"].get("corrections", 0), 0)
        self.assertEqual(len(m["impl"]["merge_conflict_history"]), 2)
        self.assertEqual(set(m["impl"]["merge_conflict"]), CONFLICT_RECORD_KEYS)
        self.assertFalse(any("--hard" in a for a in log["git"]))
        self.assertFalse(any("push" in a for a in log["git"]))

    def test_resolver_context_carries_real_source_and_previous_attempts(self):
        store, log = FakeStore(), {}
        p, t, m = self.conflicted(store, log)
        ours_text = "line1\nline2 old\nline3 new\nline4\n"
        theirs_text = "line1\nline2 main\nline3\nline4\n"
        turns = []

        def git(tree, *args):
            a = [str(x) for x in args]
            if a[0] == "diff":
                return "@@ -1,2 +1,3 @@\n-old\n+new\n"
            if a[0] == "show":
                ref = a[1].split(":", 1)[0]
                return {"OURS0": ours_text, "THEIRS0": theirs_text}.get(ref, "")
            if a[0] == "rev-parse" and a[-1] == "HEAD":
                return "OURS0"
            return "SHA0"

        p.git = git
        m["impl"]["merge_conflict_history"] = [{
            "round": 1, "head": "OLDHEAD", "theirs": "THEIRS0", "paths": ["src/sofa/x.py"],
            "outcome": "rework", "reason": "prior reason",
            "edits": [{"path": "src/sofa/x.py", "old": "a", "new": "b"}]}]

        def model_turn(task, step, context, **kw):
            turns.append(context)
            return {"outcome": "resolved", "edits": [], "reason": "already ok"}, "run-1"

        p.model_turn = model_turn
        p.finalize = lambda run, out: None
        p.run_checks = lambda tree: {"passed": True}
        p.test_inventory = lambda tree: ["tests.sofa.test_x.FreshCase"]
        p.test_inventory_revision = lambda tree: "OURS0"
        p.push_branch = lambda tree, im: None
        self.assertEqual(p.validate(t), "risk-audit")
        ctx = turns[0]
        self.assertIn("contents", ctx)
        ours_slices = ctx["contents"]["src/sofa/x.py"]["ours"]
        theirs_slices = ctx["contents"]["src/sofa/x.py"]["theirs"]
        self.assertEqual(ours_slices[0]["text"], ours_text)
        self.assertTrue(ours_slices[0]["complete"])
        self.assertEqual(theirs_slices[0]["text"], theirs_text)
        self.assertEqual(ctx["previous_attempts"][0]["reason"], "prior reason")
        self.assertEqual(ctx["previous_attempts"][0]["edits"][0]["path"], "src/sofa/x.py")
        self.assertIn("whole-method", ctx["contract"])
        self.assertIn("whole-file", ctx["contract"])

    def test_whole_file_resolution_edit_is_applied(self):
        store, log = FakeStore(), {}
        p, t, m = self.conflicted(store, log)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "src" / "sofa" / "x.py"
            target.parent.mkdir(parents=True)
            ours = "one\ntwo\nthree\n"
            target.write_text(ours, encoding="utf-8")
            p.apply_resolution(root, ["src/sofa/x.py"], [
                {"path": "src/sofa/x.py", "old": ours, "new": "merged\n"}])
            self.assertEqual(target.read_text(encoding="utf-8"), "merged\n")
            self.assertIn(["add", "--", "src/sofa/x.py"], log["git"])

    def test_large_file_source_is_windowed_around_conflict_hunks(self):
        text = "".join("line %d\n" % n for n in range(1, 301))
        whole = Promoter._content_excerpts(text, [(150, 150)], limit=10000)
        self.assertEqual(len(whole), 1)
        self.assertTrue(whole[0]["complete"])
        windowed = Promoter._content_excerpts(text, [(150, 150)], radius=3, limit=1000)
        self.assertEqual(len(windowed), 1)
        self.assertFalse(windowed[0]["complete"])
        self.assertLessEqual(windowed[0]["start"], 147)
        self.assertGreaterEqual(windowed[0]["end"], 153)
        self.assertIn("line 150\n", windowed[0]["text"])
        self.assertIn(windowed[0]["text"], text)

    def test_a_plain_rework_outcome_keeps_the_ordinary_rework_route(self):
        # Boundary of the reject path: only outcome 'unresolvable' resets the worktree to origin/main and
        # records 'rejected'. A resolver that asks for plain rework keeps the ordinary route - rework with
        # corrections+1, no reset, no 'rejected' outcome, no push.
        store, log = FakeStore(), {}
        p, t, m = self.conflicted(store, log)

        def model_turn(task, step, context, **kw):
            return {"outcome": "rework", "note": "fix the finding first"}, "run-2"

        p.model_turn = model_turn
        p.finalize = lambda run, out: None
        pushed = []
        p.run_checks = lambda tree: {"passed": True}
        p.push_branch = lambda tree, im: pushed.append(im["impl"]["branch"])
        p.close_item = lambda *a, **kw: None
        p.merge_pull_request = lambda *a, **kw: True
        self.assertEqual(p.validate(t), "implement")
        self.assertNotIn("outcome", m["impl"]["merge_conflict"])
        self.assertEqual(m["impl"]["corrections"], 1)
        self.assertIn("merge conflict not resolved", m["impl"]["last_correction"])
        self.assertFalse(any("--hard" in a for a in log["git"]))
        self.assertFalse(any("push" in a for a in log["git"]))

    def test_an_out_of_scope_edit_is_refused_not_written(self):
        # The resolver may only touch the recorded conflicted paths, and the commit stages exactly those files.
        store, log = FakeStore(), {}
        p, t, m = self.conflicted(store, log)
        writes = []

        def model_turn(task, step, context, **kw):
            return {"outcome": "resolved", "edits": [{"path": "src/sofa/y.py", "old": "a", "new": "b"},
                                                      {"path": "src/sofa/x.py", "old": "ours",
                                                       "new": "theirs"}]}, "run-1"

        p.model_turn = model_turn
        p.finalize = lambda run, out: None
        p.write = lambda tree, edits: writes.extend(e["path"] for e in edits)
        p.run_checks = lambda tree: {"passed": True}
        p.push_branch = lambda tree, im: None
        self.assertEqual(p.validate(t), "risk-audit")
        self.assertEqual(writes, ["src/sofa/x.py"])                       # never the unconflicted path
        self.assertIn("implement.merge_conflict_edit_refused", log["logs"])
        self.assertTrue(any(a[:2] == ["add", "--"] for a in log["git"]))  # staged explicitly
        self.assertFalse(any("-am" in a for a in log["git"]))             # never a blanket commit

    def test_a_committed_resolution_is_not_replayed_on_reentry(self):
        # A crash after the commit leaves the cursor at merge-conflict; re-entry must resume at the checks
        # instead of re-running the turn against the pre-resolution revisions.
        store, log = FakeStore(), {}
        p, t, m = self.conflicted(store, log)
        m["impl"]["head"] = "RESOLVED1"
        fake = p.git
        p.git = lambda tree, *a: ("RESOLVED1" if [str(x) for x in a] == ["rev-parse", "HEAD"]
                                  else fake(tree, *a))
        turns = []

        def model_turn(task, step, context, **kw):
            turns.append(step)
            return {"outcome": "resolved", "edits": []}, "run-1"

        p.model_turn = model_turn
        p.finalize = lambda run, out: None
        p.run_checks = lambda tree: {"passed": True}
        p.push_branch = lambda tree, im: None
        self.assertEqual(p.validate(t), "risk-audit")
        self.assertEqual(turns, [])                                       # no stale replay
        self.assertIn("implement.merge_conflict_resume", log["logs"])

    def test_a_resolution_committed_before_the_head_write_is_not_replayed(self):
        # The resume guard must not depend on impl["head"]: merge() never writes it, so a crash between the
        # resolution commit and the impl["head"] write re-entered with a bare merge_conflict record. HEAD differs
        # from the recorded ours there, and that alone identifies the resolution commit, so the turn is skipped.
        store, log = FakeStore(), {}
        p, t, m = self.conflicted(store, log)
        self.assertNotIn("head", m["impl"])                              # merge() records the conflict only
        fake = p.git
        p.git = lambda tree, *a: ("RESOLVED1" if [str(x) for x in a] == ["rev-parse", "HEAD"]
                                  else fake(tree, *a))
        turns = []

        def model_turn(task, step, context, **kw):
            turns.append(step)
            return {"outcome": "resolved", "edits": []}, "run-1"

        p.model_turn = model_turn
        p.finalize = lambda run, out: None
        p.run_checks = lambda tree: {"passed": True}
        p.push_branch = lambda tree, im: None
        self.assertEqual(p.validate(t), "risk-audit")
        self.assertEqual(turns, [])                                       # resumed at the checks, not replayed
        self.assertIn("implement.merge_conflict_resume", log["logs"])

    def test_a_return_to_review_keeps_the_pull_request_queue_label(self):
        # The projection re-adds a label present in both the add set and the item's cursor labels; that re-add is
        # how a return to review stays in the pull-request queue instead of relying on the label being untouched.
        store = FakeStore()
        t = item("merge", ["sofa:q-pull-request", "sofa:next-merge"])
        self.assertEqual(promoter(store).project_validate(t, t["metadata"]["sofa"], "adversarial-review"),
                         "adversarial-review")
        args = store.calls[-1]
        self.assertIn("sofa:q-pull-request", args["add"])
        self.assertNotIn("sofa:q-pull-request", args["remove"])
        self.assertEqual(args["remove"], ["sofa:next-merge"])

    def test_a_missing_pull_request_number_is_reopened_not_refused(self):
        # A record with opened=True and number=None made merge refuse "no pull request to merge" on every attempt
        # until the item was held (sofa-e796460b). merge must adopt a forge pull request for the branch if one
        # exists, else re-open it, and only refuse what it still cannot open.
        store, log = FakeStore(), {}
        p, t = self.worker(store, log)
        m = t["metadata"]["sofa"]
        m["impl"]["pull_request"] = {"branch": "sofa/task-sofa-1", "opened": True, "number": None}
        p.find_pull_request = lambda branch: None
        reopened = []

        def push_and_open(task, mm, tree, head):
            reopened.append(head)
            return {"branch": "sofa/task-sofa-1", "opened": True, "number": 143, "url": "u"}

        p.push_and_open = push_and_open
        p.integrate_main = lambda tree: (False, [])
        p.run_checks = lambda tree: {"passed": True}
        p.merge_pull_request = lambda task, number: True
        p.refresh_main = lambda: None
        p.cleanup = lambda mm: None
        p.close_item = lambda *a, **kw: None
        self.assertEqual(p.merge(t, m), "closed-successful")
        self.assertEqual(reopened, ["OURS0"])                      # HEAD from the git fake
        self.assertEqual(m["impl"]["pull_request"]["number"], 143)

    def test_forge_refusal_with_local_conflict_uses_conflict_outcome(self):
        # c6: a 405 refusal whose local trial merge of origin/main conflicts routes to the merge-conflict
        # outcome with the conflicting paths — never to the generic rework reason "pull request could not
        # be merged (conflict or checks)".
        store, log = FakeStore(), {}
        p, t = self.worker(store, log)
        m = t["metadata"]["sofa"]
        p.integrate_main = lambda tree: (False, [])
        p.run_checks = lambda tree: {"passed": True}
        p.comment = lambda number, body: log.setdefault("comments", []).append(body)
        p.git = self.refused_probe_git(log)
        exc = HTTPError("u", 405, "not mergeable", {}, io.BytesIO(b'{"message":"Merge conflict"}'))
        with patch("sofa.promote.local_json", side_effect=exc):
            result = p.merge(t, m)
        self.assertEqual(result, "merge-conflict")             # the conflict outcome, not rework
        self.assertEqual(m["next_step"], "merge-conflict")
        self.assertNotIn("park_reason", m)
        mc = m["impl"].get("merge_conflict") or {}
        self.assertEqual(mc.get("paths"), ["src/sofa/x.py"])   # the trial merge's conflicting paths
        self.assertNotIn("could not be merged",
                         str(m["impl"].get("last_correction") or ""))  # not the generic rework reason
        adds = store.calls[-1]["add"] if store.calls else []
        self.assertNotIn("sofa:next-implement", adds)          # never routed back to implementation

    def test_conflict_paths_never_push_or_force_push_main(self):
        # c4: across the resolver (resolve) and rework (reject) turns every push targets the task branch
        # only — never refs/heads/main, never --force onto main; the only refspecs are
        # HEAD:refs/heads/sofa/task-*.
        argvs = []

        def fake(conflicting):
            state = {"merged": False}

            def git(tree, *args):
                a = [str(x) for x in args]
                argvs.append(a)
                if "fetch" in a:
                    return ""
                if a[0] == "merge" or (a[0] == "-c" and "merge" in a[1:]):
                    if conflicting and not ("-X" in a and "ours" in a):
                        raise Refused("CONFLICT (content): Merge conflict in src/sofa/x.py")
                    state["merged"] = True
                    return "MERGED0"
                if a[0].startswith("diff"):
                    if "--diff-filter=U" in a:
                        return "src/sofa/x.py\n"
                    if "--" in a:
                        i = a.index("--")
                        return " ".join("DIFF(%s)" % q for q in a[i + 1:] if not q.startswith("-"))
                    return "src/sofa/x.py\nsrc/sofa/y.py\n"
                if a[0] == "rev-parse":
                    if a[-1] == "HEAD" and state["merged"]:
                        return "AFTER0"
                    return "OURS0" if a[-1] == "HEAD" else "THEIRS0"
                if a[0] == "merge-base":
                    return "BASE0"
                return "SHA0"
            return git

        # resolve turn: the recorded conflict is resolved and the real push_branch pushes the branch
        store, log = FakeStore(), {}
        p, t, m = self.conflicted(store, log)

        def model_turn(task, step, context, **kw):
            return {"outcome": "resolved", "edits": [{"path": "src/sofa/x.py", "old": "ours",
                                                      "new": "theirs"}], "note": "ok"}, "run-1"

        p.model_turn = model_turn
        p.finalize = lambda run, out: None
        p.write = lambda *a, **kw: None
        p.run_checks = lambda tree: {"passed": True}
        p.git = fake(True)
        self.assertEqual(p.validate(t), "risk-audit")

        # reject turn: a clean integration, then the forge refuses; the task returns to implement
        store2, log2 = FakeStore(), {}
        p2, t2 = self.worker(store2, log2)
        m2 = t2["metadata"]["sofa"]
        p2.run_checks = lambda tree: {"passed": True}
        p2.merge_pull_request = lambda task, number: False
        p2.git = fake(False)
        self.assertEqual(p2.merge(t2, m2), "implement")

        pushes = [a for a in argvs if "push" in a]
        self.assertTrue(pushes)                    # real pushes recorded: not a vacuous pass
        for a in pushes:
            self.assertIn("origin", a, a)
            # The refspec is the token after the remote: the lease's own 'refs/...' expect token sits inside
            # --force-with-lease= and must not be read as a second destination element.
            specs = [a[i + 1] for i, x in enumerate(a[:-1]) if x == "origin"]
            self.assertEqual(len(specs), 1, a)     # exactly one refspec: never a second destination element
            # The destination is pinned by equality, not startswith: 'HEAD:refs/heads/sofa/task-x:refs/heads/main'
            # keeps startswith() true, so a main-targeting destination is rejected only by the exact form.
            self.assertEqual(specs[0].split(":")[-1], "refs/heads/sofa/task-sofa-1", a)
            self.assertNotIn("refs/heads/main", a)  # never main
        self.assertFalse(any("refs/heads/main" in x for a in argvs for x in a))

    def test_no_forge_credentials_report_non_mergeable_and_keep_the_rework_route(self):
        # The forge-access guard: with no remote or token merge_pull_request reports False and logs
        # merge.forge_unavailable, never building an API URL from a None remote. merge() then keeps the
        # rework route because the local probe could not run, and no conflict is claimed.
        store, log = FakeStore(), {}
        p, t = self.worker(store, log)
        m = t["metadata"]["sofa"]
        p.remote = lambda: None
        p.forge_token = lambda: ""
        with patch("sofa.promote.local_json", side_effect=AssertionError("forge called")):
            self.assertFalse(p.merge_pull_request(t, 9))
        self.assertIn("merge.forge_unavailable", log["logs"])
        p.integrate_main = lambda tree: (False, [])
        p.run_checks = lambda tree: {"passed": True}
        p.trial_merge_conflicts = lambda tree: None
        self.assertEqual(p.merge(t, m), "implement")
        self.assertIn("could not be merged", m["impl"]["last_correction"])
        self.assertIn("forge unavailable", m["impl"]["last_correction"])
        self.assertIn("local trial merge could not run", m["impl"]["last_correction"])
        self.assertNotIn("merge_conflict", m["impl"])

    def test_a_conflict_routes_even_without_forge_access(self):
        # comment() returns early when remote/token are absent, so the forge-free route still records the
        # conflict and reaches the resolver instead of dying before project_validate persists an outcome.
        store, log = FakeStore(), {}
        p, t = self.worker(store, log)
        m = t["metadata"]["sofa"]
        p.remote = lambda: None
        p.forge_token = lambda: ""
        p.comment = Promoter.comment.__get__(p)
        p.integrate_main = lambda tree: (False, ["src/sofa/x.py"])
        self.assertEqual(p.merge(t, m), "merge-conflict")
        self.assertEqual(m["impl"]["merge_conflict"]["paths"], ["src/sofa/x.py"])

    def test_probe_failures_are_unknown_never_a_conflict(self):
        # Every probe call failure (worktree add, fetch, unmerged-path diff, worktree remove) leaves the
        # trial unknown: no conflict record, no resolver turn, and the original rework reason survives.
        events, calls = [], []

        def probe_git(log, failing):
            def git(tree, *args):
                a = [str(x) for x in args]
                log.setdefault("git", []).append((str(tree), a))
                if a[0] == "rev-parse" and failing == "rev-parse":
                    # 9681d3c6: rev-parse is read before the scratch worktree exists, so its failure is the
                    # probe's own can't-run case and must return None, not raise out of merge().
                    raise Refused("rev-parse refused")
                if a[0] == "rev-parse":
                    return "OURS0" if a[-1] == "HEAD" else "THEIRS0"
                if a[0] == "worktree" and "add" in a and failing == "worktree":
                    raise Refused("worktree add refused")
                if a[0] == "worktree" and "remove" in a and failing == "remove":
                    raise Refused("worktree remove refused")
                if "fetch" in a and failing == "fetch":
                    raise Refused("fetch refused")
                if failing in ("diff", "remove") and "merge" in a and "--abort" not in a:
                    raise Refused("CONFLICT (content): Merge conflict in src/sofa/x.py")
                if a[0] == "diff" and failing in ("diff", "remove"):
                    # 'remove' refuses the unmerged-path diff too, so trial_merge_conflicts returns None
                    # while its finally still tries the cleanup and logs merge.trial_merge_cleanup_failed.
                    raise Refused("diff refused")
                return "SHA0"
            return git

        for failing in ("rev-parse", "worktree", "fetch", "remove", "diff"):
            store, log = FakeStore(), {}
            p, t = self.worker(store, log)
            m = t["metadata"]["sofa"]
            p.integrate_main = lambda tree: (False, [])
            p.run_checks = lambda tree: {"passed": True}
            p.merge_pull_request = lambda task, number: False
            p.git = probe_git(log, failing)
            self.assertIsNone(p.trial_merge_conflicts("/wt"))
            self.assertEqual(p.merge(t, m), "implement")
            self.assertNotIn("merge_conflict", m["impl"])
            self.assertIn("could not be merged", m["impl"]["last_correction"])
            events.extend(log.get("logs", []))
            calls.extend(log.get("git", []))
        self.assertIn("merge.trial_merge_unavailable", events)
        self.assertIn("merge.trial_merge_cleanup_failed", events)
        # The probe reads origin/main in its own scratch worktree, never in the task tree.
        self.assertTrue([c for c in calls if "fetch" in c[1] and c[0] != "/wt"])
        for tree, a in calls:
            if "fetch" in a:
                self.assertEqual(a[-2:], ["origin", "main"])   # pins the refspec the fakes ignore
            if "merge" in a and "worktree" not in a:
                self.assertEqual(a[-1], "origin/main")

    def test_a_parked_conflict_records_the_latest_attempts_provenance(self):
        # The park branch must not pair this attempt's paths with an earlier round's base/ours/theirs.
        store, log = FakeStore(), {}
        p, t = self.worker(store, log)
        m = t["metadata"]["sofa"]
        m["impl"]["merge_conflict"] = {"paths": ["src/sofa/x.py"], "base": "OLD0", "ours": "OLD1",
                                       "theirs": "OLD2", "round": 2}
        p.integrate_main = lambda tree: (False, ["src/sofa/z.py"])
        self.assertEqual(p.merge(t, m), "parked")
        mc = m["impl"]["merge_conflict"]
        self.assertEqual(mc["paths"], ["src/sofa/z.py"])
        self.assertEqual((mc["base"], mc["ours"], mc["theirs"]), ("BASE0", "OURS0", "THEIRS0"))
        self.assertEqual(mc["round"], 2)

    def test_unresolvable_resolution_does_not_call_rework_or_reset(self):
        # The unresolvable path is separate from implementation correction budget: it never calls the rework
        # transition, never resets or discards the branch, and never pushes anything.
        store, log = FakeStore(), {}
        p, t, m = self.conflicted(store, log)
        turns = []

        def model_turn(task, step, context, **kw):
            turns.append((step, context))
            return {"outcome": "unresolvable", "reason": "hunks disagree on the API shape"}, "run-1"

        p.model_turn = model_turn
        p.finalize = lambda run, out: None
        p.send_to_rework = lambda *a, **kw: self.fail("unresolvable conflict must not spend implementation rework")
        self.assertEqual(p.validate(t), "merge")
        self.assertEqual(len(turns), 1)
        self.assertEqual(turns[0][1]["outcomes"], ["resolved", "rework", "unresolvable"])
        self.assertIn("unresolvable", turns[0][1]["contract"])
        self.assertNotIn("run", m["impl"].get("merge_conflict", {}))
        self.assertEqual(set(m["impl"]["merge_conflict"]), CONFLICT_RECORD_KEYS)
        self.assertEqual(m["impl"]["merge_conflict"]["paths"], ["src/sofa/x.py"])
        self.assertEqual(m["impl"]["merge_conflict"]["round"], 1)
        self.assertEqual(m["impl"]["merge_conflict_history"][0]["reason"], "hunks disagree on the API shape")
        self.assertEqual(m["impl"].get("corrections", 0), 0)
        self.assertFalse([a for a in log["git"] if a[:2] == ["reset", "--hard"]])
        self.assertFalse([a for a in log["git"] if "push" in a])

    def test_a_clean_trial_merge_on_a_forge_refusal_keeps_the_rework_route(self):
        # The probe's tri-state on the refusal route: [] means the scratch merge of origin/main ran and was
        # clean, so the refused merge is a red required check or forge state, not a conflict. merge() must keep
        # the generic rework reason, record no conflict and never ask for a resolver turn.
        store, log = FakeStore(), {}
        p, t = self.worker(store, log)
        m = t["metadata"]["sofa"]
        p.integrate_main = lambda tree: (False, [])
        p.run_checks = lambda tree: {"passed": True}
        p.merge_pull_request = lambda task, number: False
        turns = []

        def fake(tree, *args):
            a = [str(x) for x in args]
            log.setdefault("git", []).append(a)
            if a[0] == "rev-parse":
                return "OURS0" if a[-1] == "HEAD" else "THEIRS0"
            return ""                  # worktree add, fetch and the trial merge all succeed: a clean trial

        def model_turn(*a, **kw):
            turns.append(a)
            return {}, "run-1"

        p.git = fake
        p.model_turn = model_turn
        self.assertEqual(p.merge(t, m), "implement")
        self.assertEqual(m["next_step"], "implement")
        self.assertEqual(turns, [])                       # no resolver turn for a clean trial
        self.assertNotIn("merge_conflict", m["impl"])     # nothing conflicted, so nothing is recorded
        self.assertIn("could not be merged", m["impl"]["last_correction"])

    def test_an_unmeasurable_fresh_base_diff_keeps_the_round_cap(self):
        # A failed staleness diff is unknown, not proof the conflicted paths changed: the cap still parks.
        store, log = FakeStore(), {}
        p, t = self.worker(store, log)
        m = t["metadata"]["sofa"]
        m["impl"]["merge_conflict"] = {"paths": ["src/sofa/x.py"], "base": "BASE0", "ours": "OURS0",
                                       "theirs": "THEIRS0", "round": 2}
        p.integrate_main = lambda tree: (False, ["src/sofa/x.py"])
        base_git = p.git

        def git(tree, *args):
            a = [str(x) for x in args]
            if a[0] == "rev-parse" and a[-1] == "origin/main":
                return "THEIRS1"
            if a[0] == "diff" and "THEIRS0" in a and "THEIRS1" in a:
                raise Refused("diff refused")
            return base_git(tree, *args)

        p.git = git
        self.assertEqual(p.merge(t, m), "parked")
        self.assertEqual(m["impl"]["merge_conflict"]["round"], 2)

    def test_a_forge_refusal_conflict_resolves_on_the_task_tree(self):
        # The forge-refusal route records the conflict from a scratch probe; the resolver applies to the
        # task tree, which was never merge-attempted, and returns the resolution to review.
        store, log = FakeStore(), {}
        p, t = self.worker(store, log)
        m = t["metadata"]["sofa"]
        p.integrate_main = lambda tree: (False, [])
        p.run_checks = lambda tree: {"passed": True}
        p.merge_pull_request = lambda task, number: False
        p.git = self.refused_probe_git(log)
        self.assertEqual(p.merge(t, m), "merge-conflict")
        self.assertEqual(m["impl"]["merge_conflict"]["paths"], ["src/sofa/x.py"])
        p.model_turn = lambda *a, **kw: ({"outcome": "resolved", "edits": [], "note": "ok"}, "run-1")
        p.finalize = lambda run, out: None
        p.write = lambda *a, **kw: None
        p.test_inventory = lambda tree: ["tests.sofa.test_x.FreshCase"]
        p.test_inventory_revision = lambda tree: "RESOLVED1"
        p.push_branch = lambda tree, im: None
        self.assertEqual(p.validate(t), "risk-audit")
        self.assertEqual(m["impl"]["test_inventory_revision"], "RESOLVED1")
        # No no-main assertion here: push_branch is stubbed to a no-op above, so this case records no push
        # argv and such a check would pass vacuously. The push guarantee lives in
        # test_conflict_paths_never_push_or_force_push_main, which drives the real push_branch across the
        # resolve and reject turns and pins destination equality on HEAD:refs/heads/sofa/task-*.



    def test_a_trial_merge_probe_leaves_no_scratch_directory_behind(self):
        # 2287a5f7: the fake answers `worktree remove` with success without touching the filesystem, so the
        # finally's rmtree is what deletes the real mkdtemp'd directory. Nothing may leak into the temp dir.
        store, log = FakeStore(), {}
        p, t = self.worker(store, log)

        def git(tree, *args):
            a = [str(x) for x in args]
            log.setdefault("git", []).append(a)
            if a[0] == "rev-parse":
                return "OURS0"
            return ""                     # worktree add/remove, fetch and the trial merge all report success

        p.git = git
        self.assertEqual(p.trial_merge_conflicts("/wt"), [])
        added = [a for a in log["git"] if a[0] == "worktree" and "add" in a]
        self.assertEqual(len(added), 1)
        self.assertFalse(Path(added[0][-2]).exists())   # the registered scratch dir is gone

    def test_an_oserror_cleanup_failure_keeps_the_probe_result_and_prunes(self):
        # 3ad243bd / c90de5bf / e84f032b: the finally catches the same failure set the body does, so an OSError
        # from `worktree remove` neither escapes nor discards the computed tri-state; the fallback deletes the
        # directory and prunes the stale registration it would otherwise leave in the shared repository.
        store, log = FakeStore(), {}
        p, t = self.worker(store, log)

        def git(tree, *args):
            a = [str(x) for x in args]
            log.setdefault("git", []).append(a)
            if a[0] == "worktree" and "remove" in a:
                raise OSError("worktree remove failed")
            if a[0] == "rev-parse":
                return "OURS0"
            return ""

        p.git = git
        self.assertEqual(p.trial_merge_conflicts("/wt"), [])   # the result survives the cleanup failure
        self.assertIn("merge.trial_merge_cleanup_failed", log.get("logs", []))
        self.assertIn(["worktree", "prune"], log["git"])        # no stale admin entry outlives the dir
        added = [a for a in log["git"] if a[0] == "worktree" and "add" in a]
        self.assertEqual(len(added), 1)
        self.assertFalse(Path(added[0][-2]).exists())

    def test_a_stale_trial_worktree_is_reclaimed_and_a_young_one_is_kept(self):
        # 7e344533: a runner killed mid-probe leaves a sofa-trial-merge-* worktree registered in the shared
        # repository. The sweep must delete the stale directory and prune the registration, while leaving a
        # concurrently running probe's young worktree untouched - the recovery path the scratch-leak fix added.
        import os
        import time as _time
        store, log = FakeStore(), {}
        p, t = self.worker(store, log)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        stale = Path(tmp.name) / "sofa-trial-merge-stale0"
        young = Path(tmp.name) / "sofa-trial-merge-young0"
        stale.mkdir()
        young.mkdir()
        old = _time.time() - 7200            # two hours: past the one-hour reclaim threshold
        os.utime(stale, (old, old))          # young keeps the mtime mkdir gave it: a live probe
        listing = "\n".join(["worktree /repo/main", "worktree " + str(stale), "worktree " + str(young)])

        def git(tree, *args):
            a = [str(x) for x in args]
            log.setdefault("git", []).append(a)
            if a[0] == "worktree" and "list" in a:
                return listing
            if a[0] == "rev-parse":
                return "OURS0"
            return ""                     # worktree add/remove, fetch and the trial merge all succeed

        p.git = git
        self.assertEqual(p.trial_merge_conflicts("/wt"), [])
        self.assertFalse(stale.exists())      # the stale registration's directory is deleted
        self.assertTrue(young.exists())       # a live probe's worktree is never reclaimed
        self.assertIn(["worktree", "prune"], log["git"])   # no stale admin entry outlives the directory


class ReviewContextDiagnosticsTests(unittest.TestCase):
    def test_review_record_and_context_event(self):
        from diwan import encode
        events, seen = [], []
        p = promoter(FakeStore())
        p.perspectives = lambda m: (["review-behavior"], 1)
        p.tree_of = lambda m: "/wt"
        p.diff_base = lambda tree, base, head: base or "EMPTY"
        p.git = lambda tree, *args: "HEAD0" if args[:1] == ("rev-parse",) else "SHA0"
        p.log = lambda event, **kw: events.append((event, kw))
        p.comment = lambda number, body: None
        p.finalize = lambda run, out: None
        p.send_to_polish = lambda task, m: "implement"
        p.project_validate = lambda task, m, nxt, **kw: nxt
        p.probe_base = lambda finding, base, head=None: "present"
        p.record_observation = lambda task, m, key, f, head=None, probes=None: {
            "id": "sofa-follow-" + key, "title": "follow-up"}
        previous = {"old-%d" % i: finding("minor") for i in range(174)}
        current = []
        for i in range(4):
            f = finding("minor")
            f.update(status="open", cause="open-%d" % i, signature="open-%d" % i,
                     location="src/sofa/open-%d.py" % i)
            current.append(f)
        for i in range(125):
            f = finding("major")
            f.update(status="addressed", cause="addressed-%d" % i,
                     signature="addressed-%d" % i, location="src/sofa/addressed-%d.py" % i)
            current.append(f)
        for i in range(45):
            f = finding("minor", "pre-existing-unrelated")
            f.update(status="follow-up", cause="follow-%d" % i, signature="follow-%d" % i,
                     location="src/sofa/follow-%d.py" % i)
            current.append(f)

        def model_turn(task, step, context, **kw):
            seen.append(context)
            return report("LGTM", current), "run-1"

        p.model_turn = model_turn
        t = item("adversarial-review", ["sofa:q-pull-request", "sofa:next-adversarial-review"])
        t["title"], t["description"] = "T", "d"
        t["metadata"]["sofa"]["impl"] = {
            "base": "BASE0",
            "adversarial_review": {"decision": "rework", "findings": previous, "open": previous}}
        self.assertEqual(p.review(t, t["metadata"]["sofa"]), "implement")
        context = dict(seen[0])
        context.pop("assigned_perspective", None)
        found = [kw for name, kw in events if name == "implement.review_context"]
        self.assertEqual(len(found), 1)
        event = found[0]
        self.assertEqual(event.get("history"), 174)
        self.assertEqual(event.get("carried"), len(seen[0]["previous_findings"]))
        self.assertEqual(event.get("open"), 4)
        self.assertEqual(event.get("addressed"), 125)
        self.assertEqual(event.get("follow_up"), 45)
        self.assertEqual(event.get("bytes"), len(encode(context).encode("utf-8")))
        review = t["metadata"]["sofa"]["impl"]["adversarial_review"]
        keys = ("history", "carried", "open", "addressed", "follow_up", "bytes")
        self.assertEqual(review.get("context_counts"), {key: event.get(key) for key in keys})
        for key in ("decision", "reviewers", "verdicts", "findings", "open", "out_of_scope", "follow_ups"):
            self.assertIn(key, review)

    def test_request_bound_per_perspective(self):
        import sofa.implement as implement_module
        events = []
        p = promoter(FakeStore())
        p.perspectives = lambda m: (["p1", "p2"], 2)
        p.tree_of = lambda m: "/wt"
        p.diff_base = lambda tree, base, head: base or "EMPTY"
        p.git = lambda tree, *args: "HEAD0" if args[:1] == ("rev-parse",) else "SHA0"
        p.log = lambda event, **kw: events.append((event, kw))
        p.comment = lambda number, body: None
        p.finalize = lambda run, out: None
        p.project_validate = lambda task, m, nxt, **kw: nxt
        p.band = lambda step, meta=None: {"budget_class": "standard", "max_iterations": 1}

        class Ledger:
            def admit(self, pins):
                return "run-1"

            def begin_request(self, run, route, estimate, cap):
                return "request-1"

            def settle(self, *args, **kwargs):
                pass

        p.ledger = Ledger()

        class Gateway:
            def __init__(self, *args, **kwargs):
                pass

            def health(self, route):
                pass

            def infer(self, request, route, messages, cap):
                content = json.dumps({"verdict": "LGTM", "change_risk": "low",
                                      "evidence": "x", "findings": []})
                choice = {"finish_reason": "stop",
                          "message": {"role": "assistant", "content": content}}
                return "receipt", 0, 1, 1, [choice]

        def fake_bundle(*args, **kwargs):
            return {"prompt": "", "perspectives": {"p1": "one", "p2": "two"}}

        t = item("adversarial-review", ["sofa:q-pull-request", "sofa:next-adversarial-review"])
        t["title"], t["description"] = "T", "d"
        t["priority"] = 2
        t["metadata"]["sofa"]["impl"] = {"base": "BASE0"}
        with patch.object(implement_module, "bundle_for_step", side_effect=fake_bundle), \
                patch.object(implement_module, "answer_schema", return_value={"properties": {}}), \
                patch.object(implement_module, "result",
                             side_effect=lambda content, bundle: json.loads(content)), \
                patch.object(implement_module, "reserve_classes",
                             return_value={"standard": {"tokens": 1000, "usd": 0}}), \
                patch.object(implement_module, "take_reported_cost", return_value=None), \
                patch.object(implement_module, "answer_problem", return_value=None), \
                patch.object(implement_module, "operator_boundary_note", return_value=""), \
                patch("sofa.project_planner.StaticModel", Gateway):
            self.assertEqual(p.review(t, t["metadata"]["sofa"]), "merge")
        requests = [kw for name, kw in events if name == "implement.request"]
        self.assertEqual(len(requests), 2)
        for event in requests:
            self.assertIsInstance(event.get("input_bound"), int)
            self.assertGreater(event["input_bound"], 0)
        contexts = [kw for name, kw in events if name == "implement.review_context"]
        self.assertEqual(len(contexts), 1)


class ReviewContextTests(unittest.TestCase):
    """bd22f0c6 / b8515f6b: the review prompt reads the previous round's open set the way
    review_convergence reads it - membership, not truthiness - so a legacy record still hands its findings
    over and a record with both keys and an empty open set hands over {}, never the addressed echoes."""

    def previous_findings(self, previous):
        store = FakeStore()
        p = promoter(store)
        p.tree_of = lambda m: "/wt"
        p.diff_base = lambda tree, base, head: base
        p.git = lambda tree, *a: "SHA0"
        p.log = lambda event, **kw: None
        p.comment = lambda number, body: None
        seen = []

        def model_turn(task, step, context, **kw):
            seen.append(context["previous_findings"])
            return report("LGTM", []), "run-1"

        p.model_turn = model_turn
        p.finalize = lambda run, out: None
        t = item("adversarial-review", ["sofa:q-pull-request"])
        t["title"], t["description"] = "T", "d"
        t["metadata"]["sofa"]["impl"] = {"base": "BASE0", "pull_request": {"number": 9},
                                         "adversarial_review": previous}
        self.assertEqual(p.validate(t), "merge")
        return sorted(seen[0])

    def test_a_legacy_findings_record_still_reaches_the_reviewers(self):
        previous = {"decision": "rework", "findings": {"a": finding("minor")}}
        self.assertEqual(self.previous_findings(previous), ["a"])

    def test_an_empty_open_set_beside_legacy_findings_hands_over_nothing(self):
        previous = {"decision": "rework", "open": {}, "findings": {"a": finding("minor")}}
        self.assertEqual(self.previous_findings(previous), [])


class PullRequestLookupTests(unittest.TestCase):
    def test_find_pull_request_walks_the_forge_pages(self):
        # The forge caps a page at 50 regardless of the asked limit, so an old pull request for a long-lived
        # branch is not on page 1. A single-page lookup returned None, and push_and_open's 409 fallback then
        # recorded opened=True with no number, so merge held (sofa-e796460b's PR #80 was on page 2).
        import sofa.implement as impl_mod
        p = promoter()
        p.remote = lambda: {"host": "codeberg.org", "owner": "o", "repo": "r"}
        p.forge_token = lambda: "t"
        pages = {1: [{"number": i, "head": {"ref": "someone-else"}} for i in range(50)],
                 2: [{"number": 80, "head": {"ref": "sofa/task-x"}}]}
        original = impl_mod.local_json
        impl_mod.local_json = lambda url, *a: (pages[1 if "page=1" in url else 2], None)
        try:
            self.assertEqual(p.find_pull_request("sofa/task-x")["number"], 80)
            self.assertIsNone(p.find_pull_request("absent"))
        finally:
            impl_mod.local_json = original


class AbandonIdempotencyTests(unittest.TestCase):
    """c6: abandon_pull_request is idempotent through the impl.pull_request.abandoned marker.

    Written red before Worker.abandon_pull_request existed; green since the method landed. The marker is
    stored only after the forge call succeeds, and a missing pull-request number or token is a no-op.
    The resume twin executes every branch of Worker.resume_pull_request.
    """

    @staticmethod
    def worker():
        from sofa.implement import Worker

        w = Worker.__new__(Worker)
        w.remote = lambda: {"host": "h", "owner": "o", "repo": "r"}
        w.forge_token = lambda: "t"
        return w

    def test_abandon_is_idempotent(self):
        import sofa.forge as forge_module

        w = self.worker()
        calls = []

        def record(*args, **kwargs):
            calls.append(args)
            return {}, None

        task = {"id": "sofa-1", "title": "T"}
        pr = {"number": 9, "branch": "sofa/task-sofa-1", "opened": True}
        m = {"impl": {"pull_request": pr}}
        with patch.object(forge_module, "local_json", side_effect=record):
            before = len(calls)
            w.abandon_pull_request(task, m)          # first abandon: the marker is stored
            self.assertTrue(pr.get("abandoned"), "abandon must store impl.pull_request.abandoned")
            self.assertGreater(len(calls), before, "the first abandon closes the pull request on the forge")
            self.assertTrue(any("/pulls/9" in str(c[0]) for c in calls), "close targets the recorded number")
            # The first abandon already closed the pull request, so the zero-call baseline for the second
            # call is the count after it, not the pre-abandon count (0).
            before = len(calls)
            w.abandon_pull_request(task, m)          # second abandon: marker present
            self.assertEqual(len(calls), before, "second abandon with the marker present made forge calls")

    def test_abandon_closes_with_patch_not_post(self):
        # The forge's pull-request state endpoint answers POST with 405; a parked task must close its PR
        # with PATCH, while the best-effort reason comment stays a POST.
        import sofa.forge as forge_module

        w = self.worker()
        calls = []

        def record(url, headers, data, timeout, **kwargs):
            calls.append((str(url), data, kwargs.get("method")))
            return {}, None

        task = {"id": "sofa-1", "title": "T"}
        pr = {"number": 9, "opened": True}
        m = {"impl": {"pull_request": pr}, "park_reason": "capped"}
        with patch.object(forge_module, "local_json", side_effect=record):
            w.abandon_pull_request(task, m)
        close = [c for c in calls if c[0].endswith("/pulls/9")]
        comment = [c for c in calls if c[0].endswith("/issues/9/comments")]
        self.assertEqual(len(close), 1)
        self.assertEqual(close[0][2], "PATCH")
        self.assertEqual(close[0][1], {"state": "closed"})
        self.assertEqual(len(comment), 1)
        self.assertIsNone(comment[0][2])

    def test_abandon_without_a_token_is_a_noop_that_stores_no_marker(self):
        import sofa.forge as forge_module

        w = self.worker()
        w.forge_token = lambda: None
        calls = []

        def record(*args, **kwargs):
            calls.append(args)
            return {}, None

        pr = {"number": 9, "opened": True}
        m = {"impl": {"pull_request": pr}}
        with patch.object(forge_module, "local_json", side_effect=record):
            before = len(calls)
            w.abandon_pull_request({"id": "sofa-1"}, m)
            self.assertEqual(len(calls), before, "a tokenless abandon makes no forge call")
        self.assertNotIn("abandoned", pr, "a no-op must not block the retry once a token exists")

    def test_abandon_without_a_number_is_a_noop_that_stores_no_marker(self):
        import sofa.forge as forge_module

        w = self.worker()
        calls = []

        def record(*args, **kwargs):
            calls.append(args)
            return {}, None

        pr = {"branch": "sofa/task-sofa-1", "opened": True}
        m = {"impl": {"pull_request": pr}}
        with patch.object(forge_module, "local_json", side_effect=record):
            before = len(calls)
            w.abandon_pull_request({"id": "sofa-1"}, m)
            self.assertEqual(len(calls), before, "a numberless abandon makes no forge call")
        self.assertNotIn("abandoned", pr, "nothing was opened, so there is no marker to store")
        self.assertEqual(set(pr), {"branch", "opened"}, "the no-op writes no extra pull_request key")

    def test_a_refused_close_leaves_no_marker_so_a_retry_reaches_the_forge(self):
        import sofa.forge as forge_module

        w = self.worker()
        calls = []

        def record(*args, **kwargs):
            calls.append(args)
            return {}, None

        def refuse(*args, **kwargs):
            calls.append(args)
            raise Refused("forge refused the close")

        pr = {"number": 9, "opened": True}
        m = {"impl": {"pull_request": pr}}
        with patch.object(forge_module, "local_json", side_effect=refuse):
            with self.assertRaises(Refused):
                w.abandon_pull_request({"id": "sofa-1"}, m)
        self.assertNotIn("abandoned", pr, "a refused close must not store the marker")
        # The mandated abandon order posts the park-reason comment before the close, so one fully
        # refusing abandon reaches the forge twice: the swallowed comment, then the close refusal.
        self.assertEqual(len(calls), 2)
        refused_calls = len(calls)
        with patch.object(forge_module, "local_json", side_effect=record):
            w.abandon_pull_request({"id": "sofa-1"}, m)
        self.assertTrue(pr.get("abandoned"), "the retry closes the still-open pull request")
        # Only calls after the refused attempt belong to the retry; slicing from index 1 included the refused
        # attempt's own close PATCH and could never fail. A retry that stops reaching the forge is red here.
        retry = calls[refused_calls:]
        self.assertTrue(any("/pulls/9" in str(c[0]) and len(c) > 2 and c[2] == {"state": "closed"}
                            for c in retry),
                        "the retry closes the pull request on the forge")

    def test_resume_reopens_once_and_clears_the_marker(self):
        import sofa.forge as forge_module

        w = self.worker()
        calls = []

        def record(*args, **kwargs):
            calls.append(args)
            return {}, None

        pr = {"number": 9, "abandoned": True}
        m = {"impl": {"pull_request": pr}}
        with patch.object(forge_module, "local_json", side_effect=record):
            before = len(calls)
            w.resume_pull_request(m)
            self.assertGreater(len(calls), before, "resume reopens the pull request on the forge")
            self.assertTrue(any("/pulls/9" in str(c[0]) for c in calls),
                            "resume targets the recorded number, not another pull request")
            self.assertTrue(any(len(c) > 2 and c[2] == {"state": "open"} for c in calls),
                            "resume sends state=open, not a close")
            self.assertNotIn("abandoned", pr, "resume clears the marker after the reopen succeeds")
            before = len(calls)
            w.resume_pull_request(m)                 # no marker left: a no-op
            self.assertEqual(len(calls), before, "a second resume makes no forge call")

    def test_resume_without_a_number_clears_the_marker_without_a_forge_call(self):
        import sofa.forge as forge_module

        w = self.worker()
        calls = []

        def record(*args, **kwargs):
            calls.append(args)
            return {}, None

        pr = {"opened": True, "abandoned": True}
        m = {"impl": {"pull_request": pr}}
        with patch.object(forge_module, "local_json", side_effect=record):
            before = len(calls)
            w.resume_pull_request(m)
            self.assertEqual(len(calls), before, "no number means no forge call")
        self.assertNotIn("abandoned", pr, "the marker has nothing left to protect")

    def test_resume_without_a_token_keeps_the_marker_for_a_retry(self):
        import sofa.forge as forge_module

        w = self.worker()
        w.forge_token = lambda: None
        calls = []

        def record(*args, **kwargs):
            calls.append(args)
            return {}, None

        pr = {"number": 9, "abandoned": True}
        m = {"impl": {"pull_request": pr}}
        with patch.object(forge_module, "local_json", side_effect=record):
            before = len(calls)
            w.resume_pull_request(m)
            self.assertEqual(len(calls), before, "a tokenless resume makes no forge call")
        self.assertTrue(pr.get("abandoned"), "the marker survives so a later resume retries")

    def test_a_refused_reopen_keeps_the_marker(self):
        import sofa.forge as forge_module

        w = self.worker()
        pr = {"number": 9, "abandoned": True}
        m = {"impl": {"pull_request": pr}}

        def refuse(*args, **kwargs):
            raise Refused("forge refused the reopen")

        with patch.object(forge_module, "local_json", side_effect=refuse):
            with self.assertRaises(Refused):
                w.resume_pull_request(m)
        self.assertTrue(pr.get("abandoned"), "a refused reopen must keep the marker")

    def test_a_refused_park_comment_does_not_block_the_close(self):
        # The park comment is best effort: a refused comment POST never blocks the authoritative
        # close, so an abandoned pull request is closed even when the forge refuses the reason.
        import sofa.forge as forge_module

        w = self.worker()
        urls, failed = [], []

        def comment_refuses_close_lands(*args, **kwargs):
            urls.append(str(args[0]))
            if "/comments" in urls[-1]:
                raise HTTPError("u", 403, "forbidden", {}, io.BytesIO(b"no"))
            return {}, None

        pr = {"number": 9, "opened": True}
        m = {"impl": {"pull_request": pr}, "park_reason": "review needs a human decision"}
        with patch.object(forge_module, "local_json", side_effect=comment_refuses_close_lands):
            try:
                w.abandon_pull_request({"id": "sofa-1"}, m)
            except Exception as exc:                       # a wrong change lets the refusal escape
                failed.append(exc)
        self.assertEqual(failed, [], "a refused park comment must not escape abandon_pull_request")
        self.assertTrue(any(u.endswith("/pulls/9") for u in urls),
                        "the authoritative close still ran after the refused comment")
        self.assertTrue(pr.get("abandoned"), "a refused comment never blocks the close")
        self.assertNotIn("park_comment", pr, "a refused comment records no posted body")

    def test_a_retried_abandon_does_not_stack_a_second_identical_comment(self):
        # Within one metadata tree a retried abandon (marker absent because the close was refused)
        # must not post the same park-reason comment again: the posted body is remembered on the
        # pull-request record, so a retry during an outage stacks no duplicate on the forge.
        import sofa.forge as forge_module

        w = self.worker()
        comments = []

        def comment_lands_close_refuses(*args, **kwargs):
            if "/comments" in str(args[0]):
                comments.append(args[2]["body"])
                return {}, None
            raise Refused("forge refused the close")

        pr = {"number": 9, "opened": True}
        m = {"impl": {"pull_request": pr}, "park_reason": "review needs a human decision"}
        with patch.object(forge_module, "local_json", side_effect=comment_lands_close_refuses):
            with self.assertRaises(Refused):
                w.abandon_pull_request({"id": "sofa-1"}, m)
            self.assertEqual(len(comments), 1)
            with self.assertRaises(Refused):
                w.abandon_pull_request({"id": "sofa-1"}, m)
        self.assertEqual(len(comments), 1,
                         "a retried abandon must not stack a second identical park-reason comment")

    def test_the_park_reason_reaches_the_forge_escaped_not_rendered(self):
        # The park comment carries the close path's c14 reason-rendering contract: markup in the
        # reason is shown literally on the forge, never rendered. Abandon no longer delegates to
        # forge.close, so this case pins the escape on the park path itself.
        import sofa.forge as forge_module

        w = self.worker()
        urls, bodies = [], []

        def record(*args, **kwargs):
            urls.append(str(args[0]))
            if len(args) > 2 and isinstance(args[2], dict) and "body" in args[2]:
                bodies.append(args[2]["body"])
            return {}, None

        pr = {"number": 9, "opened": True}
        m = {"impl": {"pull_request": pr},
             "park_reason": "cannot park: <note> and *emphasis*\n# heading\n- item\n+ item"}
        with patch.object(forge_module, "local_json", side_effect=record):
            w.abandon_pull_request({"id": "sofa-1"}, m)
        self.assertTrue(any("/issues/9/comments" in u for u in urls),
                        "the park reason is commented on the pull request")
        self.assertTrue(any(u.endswith("/pulls/9") for u in urls),
                        "the close PATCH follows the comment")
        self.assertEqual([b for b in bodies if "<note>" in b], [],
                         "a raw reason renders as markup on the forge")
        # The block-structure characters are covered too: a line opening with '#' or '-'/'+' renders as a
        # heading or a list item unless the marker itself is escaped, so the escape class must carry them.
        self.assertEqual([b for b in bodies if "\n# heading" in b or "\n- item" in b or "\n+ item" in b], [],
                         "an unescaped block marker renders structure instead of the reason text")
        self.assertTrue(any("\\<note\\>" in b and "\\*emphasis\\*" in b for b in bodies),
                        "the reason is posted with escaped, literal markup")
        self.assertTrue(any("\\# heading" in b and "\\- item" in b and "\\+ item" in b for b in bodies),
                        "line-initial heading and list markers are escaped to their literal characters")


class ResumeOnEntryTests(unittest.TestCase):
    """c7: entering review or merge on an abandoned pull request reopens it and pops the marker.

    The reopen itself is Worker.resume_pull_request; these cases pin the two entry-point call sites in Promoter
    (review, merge), a refused reopen at either entry, and the park reason comment surviving the reopen.
    """

    @staticmethod
    def forger(calls, comments=None, refuse=False):
        """A forged adapter that records (url, payload) per call and can refuse the reopen.

        A comment POST is also appended to `comments` when one is supplied, so the "reason comment survives
        the reopen" assertion reads what the forge actually received instead of a literal nothing touches: a
        reopen that re-posted or edited the park comment would grow that list and fail the case.
        """
        def call(*args, **kwargs):
            calls.append((str(args[0]), args[2] if len(args) > 2 else None))
            if comments is not None and "/comments" in str(args[0]) and len(args) > 2 \
                    and isinstance(args[2], dict) and "body" in args[2]:
                comments.append(args[2]["body"])
            if refuse:
                raise Refused("forge refused the reopen")
            return {}, None
        return call

    @staticmethod
    def staged(events):
        """A Promoter whose model, git and merge seams are stubbed, so only the reopen call is live."""
        p = promoter(FakeStore())
        p.perspectives = lambda m: (["review-behavior"], 1)
        p.model_turn = lambda task, step, context, **kw: (
            {"verdict": "LGTM", "change_risk": "low", "evidence": "x", "findings": []}, "run")
        p.finalize = lambda run, out: None
        p.tree_of = lambda m: "/wt"
        p.git = lambda tree, *args: "HEAD0"
        p.diff_base = lambda tree, base, head: base or "EMPTY"
        p.log = lambda event, **kw: events.append(event)
        # The real Worker.resume_pull_request silently no-ops without a forge remote and token, so the
        # staged worker must present both: without them the four guards below never reach the forged
        # adapter and stay red on any host without SOFA_FORGE_TOKEN.
        p.remote = lambda: {"host": "h", "owner": "o", "repo": "r"}
        p.forge_token = lambda: "t"
        p.pull_request_state = lambda number: {"merged": False, "state": "open"}
        p.tree_exists = lambda m: True
        p.integrate_main = lambda tree: (False, [])
        p.run_checks = lambda tree: {"passed": True}
        p.merge_pull_request = lambda task, number: True
        p.refresh_main = lambda: None
        p.cleanup = lambda m: None
        p.close_item = lambda *a, **kw: None
        return p

    @staticmethod
    def abandoned_task(step):
        t = item(step, ["sofa:q-pull-request", "sofa:next-" + step])
        t["title"], t["description"] = "T", "d"
        m = t["metadata"]["sofa"]
        m["impl"] = {"base": "BASE0", "branch": "sofa/task-sofa-1",
                     "pull_request": {"number": 9, "branch": "sofa/task-sofa-1", "opened": True,
                                      "abandoned": True}}
        return t, m

    def test_review_reopens_an_abandoned_pull_request(self):
        import sofa.forge as forge_module
        calls, comments, events = [], ["parked: waiting for a human"], []
        p = self.staged(events)
        t, m = self.abandoned_task("adversarial-review")
        with patch.object(forge_module, "local_json", side_effect=self.forger(calls, comments)):
            self.assertEqual(p.review(t, m), "merge")          # the review step still completes
        self.assertTrue(any("/pulls/9" in url and payload == {"state": "open"} for url, payload in calls),
                        "entering review must PATCH state=open on the abandoned pull request")
        self.assertNotIn("abandoned", m["impl"]["pull_request"], "the marker is popped after the reopen")
        self.assertEqual([url for url, _payload in calls if "/comments" in url], [],
                         "the reopen never re-posts or edits the park reason comment")
        self.assertEqual(comments, ["parked: waiting for a human"],
                         "the abandon reason comment stays on the forge unchanged across the reopen")

    def test_merge_reopens_an_abandoned_pull_request(self):
        import sofa.forge as forge_module
        calls, comments, events = [], ["parked: waiting for a human"], []
        p = self.staged(events)
        t, m = self.abandoned_task("merge")
        with patch.object(forge_module, "local_json", side_effect=self.forger(calls, comments)):
            self.assertEqual(p.merge(t, m), "closed-successful")
        self.assertTrue(any("/pulls/9" in url and payload == {"state": "open"} for url, payload in calls),
                        "entering merge must PATCH state=open on the abandoned pull request")
        self.assertNotIn("abandoned", m["impl"]["pull_request"], "the marker is popped after the reopen")
        self.assertEqual([url for url, _payload in calls if "/comments" in url], [],
                         "the reopen never re-posts or edits the park reason comment")
        self.assertEqual(comments, ["parked: waiting for a human"],
                         "the abandon reason comment stays on the forge unchanged across the reopen")

    def test_a_refused_reopen_at_review_entry_keeps_the_marker(self):
        import sofa.forge as forge_module
        calls, events = [], []
        p = self.staged(events)
        t, m = self.abandoned_task("adversarial-review")
        with patch.object(forge_module, "local_json", side_effect=self.forger(calls, refuse=True)):
            self.assertEqual(p.review(t, m), "merge")          # a refused reopen never fails the step
        self.assertTrue(m["impl"]["pull_request"].get("abandoned"),
                        "a refused reopen leaves the marker set so a later attempt retries")
        self.assertIn("implement.resume_refused", events)

    def test_a_refused_reopen_at_merge_entry_keeps_the_marker(self):
        import sofa.forge as forge_module
        calls, events = [], []
        p = self.staged(events)
        t, m = self.abandoned_task("merge")
        with patch.object(forge_module, "local_json", side_effect=self.forger(calls, refuse=True)):
            self.assertEqual(p.merge(t, m), "closed-successful")
        self.assertTrue(m["impl"]["pull_request"].get("abandoned"),
                        "a refused reopen leaves the marker set so a later attempt retries")
        self.assertIn("implement.resume_refused", events)


class FollowupRevisionAnchorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        self.git("init", "-q")
        (self.repo / "src" / "sofa").mkdir(parents=True)
        (self.repo / "src" / "sofa" / "only_base.py").write_text("base code\n", encoding="utf-8")
        self.git("add", "-A")
        self.git("-c", "user.name=T", "-c", "user.email=t@example.com", "commit", "-q", "-m", "base")
        self.base = self.git("rev-parse", "HEAD")
        (self.repo / "src" / "sofa" / "only_base.py").unlink()
        (self.repo / "src" / "sofa" / "head_only.py").write_text("head code\n", encoding="utf-8")
        self.git("add", "-A")
        self.git("-c", "user.name=T", "-c", "user.email=t@example.com", "commit", "-q", "-m", "head")
        self.head = self.git("rev-parse", "HEAD")

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.repo), *args], check=True,
                              capture_output=True, text=True).stdout.strip()

    def test_file_followup_anchors_to_the_reviewed_base_and_cited_paths_exist_there(self):
        store = FakeStore()
        events = []
        w = Promoter(str(self.repo), ".", store, None, OP, {}, {}, {}, "stamp", "x", None)
        w.log = lambda event, **kw: events.append((event, kw))
        task = {"id": "sofa-1", "title": "T"}
        m = {"impl": {"base": self.base, "pull_request": {"number": 7}}}
        follow = {**finding("minor", "pre-existing-unrelated"),
                  "location": "src/sofa/only_base.py", "fix": "Repair the base-only file"}
        with patch("sofa.project_config.load_workflow", return_value=({}, {"profile": "mvp"}, {})):
            with patch("sofa.profile.load_profile", return_value=({"source": {"path": "src/sofa/x.py"}}, {})):
                saved = w.file_followup(task, m, "sig", follow)
        created = next(c for c in store.calls if c["op"] == "create")
        source = created["metadata"]["sofa"]["source"]
        self.assertEqual(saved["id"], "sofa-new")
        self.assertEqual(source["revision"], self.base)
        self.assertNotEqual(source["revision"], self.head)
        self.assertEqual(created["external_ref"], "sofa:review-finding:sig")
        self.assertEqual(source["path"], "src/sofa/x.py")
        self.assertEqual(events[-1][1]["pr_base"], self.base)
        subprocess.run(["git", "-C", str(self.repo), "cat-file", "-e",
                        source["revision"] + ":" + follow["location"]], check=True, capture_output=True)


class FileFollowupSourceGuardTests(unittest.TestCase):
    def test_file_followup_has_no_checkout_head_anchor(self):
        import inspect
        src = inspect.getsource(Promoter.file_followup)
        self.assertNotIn("rev-parse", src)
        self.assertNotIn("HEAD", src)


class FollowupMetadataShapeTests(unittest.TestCase):
    def test_filed_item_metadata_keeps_the_source_record_shape(self):
        store = FakeStore()
        w = promoter(store)
        task = {"id": "sofa-1", "title": "T"}
        m = {"impl": {"base": "b" * 40, "pull_request": {"number": 7}}}
        follow = {**finding("minor", "pre-existing-unrelated"), "location": "src/sofa/only_base.py",
                  "fix": "Repair the base-only file"}
        with patch("sofa.project_config.load_workflow", return_value=({}, {"profile": "mvp"}, {})):
            with patch("sofa.profile.load_profile", return_value=({"source": {"path": "src/sofa/x.py"}}, {})):
                w.file_followup(task, m, "sig", follow)
        created = next(c for c in store.calls if c["op"] == "create")
        sofa_meta = created["metadata"]["sofa"]
        self.assertEqual(sofa_meta["schema_version"], 1)
        self.assertEqual(sofa_meta["source"]["revision"], "b" * 40)
        self.assertEqual(sofa_meta["source"]["path"], "src/sofa/x.py")
        self.assertEqual(len(sofa_meta["source"]["entry_sha256"]), 64)
        self.assertEqual(sofa_meta["origin"]["kind"], "review-finding")
        self.assertEqual(sofa_meta["origin"]["signature"], "sig")
        self.assertEqual(sofa_meta["origin"]["task"], "sofa-1")


class FollowupBaseSpellingTests(unittest.TestCase):
    def test_an_uppercase_base_is_recorded_in_the_canonical_lowercase_form(self):
        store = FakeStore()
        w = promoter(store)
        task = {"id": "sofa-1", "title": "T"}
        m = {"impl": {"base": "B" * 40, "pull_request": {"number": 7}}}
        follow = {**finding("minor", "pre-existing-unrelated"), "location": "src/sofa/x.py",
                  "fix": "Repair the cited file"}
        with patch("sofa.project_config.load_workflow", return_value=({}, {"profile": "mvp"}, {})):
            with patch("sofa.profile.load_profile", return_value=({"source": {"path": "src/sofa/x.py"}}, {})):
                w.file_followup(task, m, "sig", follow)
        created = next(c for c in store.calls if c["op"] == "create")
        self.assertEqual(created["metadata"]["sofa"]["source"]["revision"], "b" * 40)


class FollowupSnapshotTests(unittest.TestCase):
    def test_every_cited_location_is_present_at_the_recorded_revision(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        repo = Path(tmp.name)

        def git(*args):
            return subprocess.run(["git", "-C", str(repo), *args], check=True,
                                  capture_output=True, text=True).stdout.strip()

        git("init", "-q")
        (repo / "src" / "sofa").mkdir(parents=True)
        (repo / "src" / "sofa" / "cited.py").write_text("cited code\n", encoding="utf-8")
        git("add", "-A")
        git("-c", "user.name=T", "-c", "user.email=t@example.com", "commit", "-q", "-m", "base")
        base = git("rev-parse", "HEAD")
        (repo / "src" / "sofa" / "cited.py").unlink()
        git("add", "-A")
        git("-c", "user.name=T", "-c", "user.email=t@example.com", "commit", "-q", "-m", "head")
        store = FakeStore()
        w = Promoter(str(repo), ".", store, None, OP, {}, {}, {}, "stamp", "x", None)
        w.log = lambda *a, **k: None
        task = {"id": "sofa-1", "title": "T"}
        m = {"impl": {"base": base, "pull_request": {"number": 7}}}
        follow = {**finding("minor", "pre-existing-unrelated"), "location": "src/sofa/cited.py",
                  "fix": "Repair the cited file"}
        with patch("sofa.project_config.load_workflow", return_value=({}, {"profile": "mvp"}, {})):
            with patch("sofa.profile.load_profile", return_value=({"source": {"path": "src/sofa/x.py"}}, {})):
                w.file_followup(task, m, "sig", follow)
        created = next(c for c in store.calls if c["op"] == "create")
        revision = created["metadata"]["sofa"]["source"]["revision"]
        self.assertEqual(revision, base)
        self.assertNotEqual(revision, git("rev-parse", "HEAD"))
        subprocess.run(["git", "-C", str(repo), "cat-file", "-e", revision + ":" + follow["location"]],
                       check=True, capture_output=True)


class FileIssueAnchorBoundaryTests(unittest.TestCase):
    def test_file_issue_still_anchors_the_checkout_head(self):
        import contextlib
        from sofa import project as project_module
        calls = []

        def fake_command(repo, env, *args):
            calls.append(args)
            return "a" * 40

        class OneShotStore:
            def create(self, **kw):
                self.created = kw
                return {"id": "sofa-fx", "title": kw["title"]}

            def issue(self, iid):
                return {"id": iid, "description": self.created.get("description")}

            def update(self, *args, **kwargs):
                pass

        store = OneShotStore()

        @contextlib.contextmanager
        def fake_serving(repo, env):
            yield store

        with patch("sofa.project.command", fake_command):
            with patch("sofa.project.serving", fake_serving):
                with patch("sofa.project_config.load_workflow", return_value=({}, {"profile": "mvp"}, {})):
                    with patch("sofa.profile.load_profile",
                               return_value=({"source": {"path": "src/sofa/x.py"}}, {})):
                        saved = project_module.file_issue(Path("."), {}, "Title", "body text")
        self.assertEqual(saved["revision"], "a" * 40)
        self.assertEqual(calls, [("git", "rev-parse", "HEAD^{commit}")])
        source = store.created["metadata"]["sofa"]["source"]
        self.assertEqual(source["revision"], "a" * 40)
        self.assertEqual(source["path"], "src/sofa/x.py")


class FollowupIdempotencyTests(unittest.TestCase):
    def test_a_refiled_finding_reuses_the_existing_item(self):
        created = []

        class ListingStore:
            def list(self, *args, **kwargs):
                return [{"id": "sofa-ex-%d" % i, "title": c["title"],
                         "external_ref": c["external_ref"]} for i, c in enumerate(created)]

            def create(self, **kw):
                created.append(kw)
                return {"id": "sofa-new-%d" % len(created), "title": kw["title"]}

            def link(self, *args, **kwargs):
                pass

        w = promoter(ListingStore())
        task = {"id": "sofa-1", "title": "T"}
        m = {"impl": {"base": "b" * 40, "pull_request": {"number": 7}}}
        follow = {**finding("minor", "pre-existing-unrelated"), "location": "src/sofa/x.py",
                  "fix": "Repair the cited file"}
        with patch("sofa.project_config.load_workflow", return_value=({}, {"profile": "mvp"}, {})):
            with patch("sofa.profile.load_profile", return_value=({"source": {"path": "src/sofa/x.py"}}, {})):
                first = w.file_followup(task, m, "sig", follow)
                second = w.file_followup(task, m, "sig", follow)
        self.assertEqual(first["id"], "sofa-new-1")
        self.assertEqual(second["id"], "sofa-ex-0")
        self.assertEqual(len(created), 1)


class FollowupProbeTests(unittest.TestCase):
    """C5: the follow-up probe matches both ref shapes a filed item can carry, and creates once.

    The idempotency key changed from `sofa:review-finding:<triple digest>` to `sofa:review-finding:<cause
    key>`. An item filed before that change keeps the old ref, so a probe that reads only the new shape
    files a second copy for a finding already filed.
    """

    class ProbeStore:
        def __init__(self, *rows):
            self.rows = [dict(r) for r in rows]
            self.created = []

        def list(self, *args, **kwargs):
            return [dict(r) for r in self.rows]

        def create(self, **kw):
            self.created.append(kw)
            return {"id": "sofa-created-%d" % len(self.created), "title": kw["title"]}

        def link(self, *args, **kwargs):
            pass

    def follow(self):
        return {**finding("minor", "pre-existing-unrelated"), "location": "src/sofa/x.py",
                "scenario": "the probe reads one ref shape only", "fix": "Repair the cited file"}

    def filed(self, store, key, follow):
        task = {"id": "sofa-1", "title": "T"}
        m = {"impl": {"base": "b" * 40, "pull_request": {"number": 7}}}
        with patch("sofa.project_config.load_workflow", return_value=({}, {"profile": "mvp"}, {})):
            with patch("sofa.profile.load_profile", return_value=({"source": {"path": "src/sofa/x.py"}}, {})):
                return promoter(store).file_followup(task, m, key, follow)

    def test_followup_probe_matches_legacy_triple_ref(self):
        # An item stored under the older triple-digest ref is the same finding: find_followup returns it and
        # file_followup never creates a second item.
        follow = self.follow()
        legacy = Promoter.legacy_followup_ref(follow)
        store = self.ProbeStore({"id": "sofa-old", "title": "old item", "external_ref": legacy})
        self.assertEqual(self.filed(store, "cause-key", follow)["id"], "sofa-old")
        self.assertEqual(store.created, [])

    def test_find_followup_probe_accepts_the_cause_ref_and_the_legacy_ref(self):
        follow = self.follow()
        cause, legacy = "sofa:review-finding:cause", Promoter.legacy_followup_ref(follow)
        w = promoter(self.ProbeStore({"id": "sofa-cause", "external_ref": cause},
                                     {"id": "sofa-legacy", "external_ref": legacy}))
        self.assertEqual(w.find_followup(cause)["id"], "sofa-cause")            # single-arg call still works
        self.assertEqual(w.find_followup(cause, legacy)["id"], "sofa-cause")
        self.assertEqual(w.find_followup("sofa:review-finding:other", legacy)["id"], "sofa-legacy")
        self.assertIsNone(w.find_followup("sofa:review-finding:other"))

    def test_followup_probe_still_dedups_the_cause_ref(self):
        cause = "sofa:review-finding:cause"
        store = self.ProbeStore({"id": "sofa-cause", "external_ref": cause})
        self.assertEqual(self.filed(store, "cause", self.follow())["id"], "sofa-cause")
        self.assertEqual(store.created, [])

    def test_the_legacy_ref_is_the_documented_triple_digest(self):
        # The recipe is spelled out here by hand instead of taken from the helper: a case that stored the
        # helper's own output verified self-consistency only, so a changed separator, field order or None
        # rendering would have silently stopped every pre-cause-key follow-up from deduping.
        follow = {"attribution": "introduced", "location": "src/sofa/x.py", "scenario": "boom"}
        triple = "introduced" + "|" + "src/sofa/x.py" + "|" + "boom"
        self.assertEqual(Promoter.legacy_followup_ref(follow),
                         "sofa:review-finding:" + hashlib.sha256(triple.encode()).hexdigest())
        # A missing field renders as the empty string, in the same fixed field order.
        absent = "introduced" + "|" + "|boom"
        self.assertEqual(Promoter.legacy_followup_ref({"attribution": "introduced", "scenario": "boom"}),
                         "sofa:review-finding:" + hashlib.sha256(absent.encode()).hexdigest())

    def test_a_blank_finding_has_no_legacy_ref_and_never_matches(self):
        # The legacy key is a digest of attribution|location|scenario. A finding with none of the three must
        # not hash to the all-empty digest: that key could coincide with an item filed from a blank finding
        # and suppress a real follow-up, so the probe falls back to the cause ref instead.
        self.assertIsNone(Promoter.legacy_followup_ref({"attribution": "", "location": "", "scenario": ""}))
        self.assertIsNone(Promoter.legacy_followup_ref(None))    # file_followup can hand over a non-record
        cause = "sofa:review-finding:cause"
        w = promoter(self.ProbeStore({"id": "sofa-blank", "external_ref": None}))
        self.assertIsNone(w.find_followup(cause, None))          # a row carrying no ref is never a match

    def test_a_broken_store_list_degrades_to_no_match_and_logs(self):
        # find_followup's declared guarantee: a probe that raised would abort the whole review step, so a broken
        # store.list() returns None and leaves review.followup_probe_failed in the run log instead.
        class BrokenStore:
            def list(self, *a, **kw):
                raise RuntimeError("store unreadable")

        events = []
        w = promoter(BrokenStore())
        w.log = lambda event, **kw: events.append(event)
        self.assertIsNone(w.find_followup("sofa:review-finding:cause"))
        self.assertIn("review.followup_probe_failed", events)

    def test_malformed_rows_are_skipped_without_raising(self):
        # A row that is not a record, or carries no id, cannot be the filed item: the probe skips it and still
        # returns the real match instead of raising AttributeError/KeyError into the review step.
        cause = "sofa:review-finding:cause"

        class RowStore:
            def list(self, *a, **kw):
                return ["not a record", {"external_ref": cause},
                        {"id": "sofa-real", "title": "real", "external_ref": cause}]

        class OnlyBadRows:
            def list(self, *a, **kw):
                return [None, 7, {"external_ref": cause}]

        self.assertEqual(promoter(RowStore()).find_followup(cause)["id"], "sofa-real")
        self.assertIsNone(promoter(OnlyBadRows()).find_followup(cause))


class ReviewConvergencePriorShapeTests(unittest.TestCase):
    """The prior open-set shapes a persisted rework record can carry: None, a non-dict, or an explicit empty dict.

    `open: {}` means the previous round left nothing open, so a major finding open now is a newcomer and
    escalates; only a missing or `None` `open` falls back to the wider `findings` map.
    """

    def test_an_empty_open_set_does_not_mask_a_newcomer_with_the_findings_map(self):
        prior = {"decision": "rework", "open": {}, "findings": {"a": finding("minor")}}
        reason, _survived = Promoter.review_convergence(prior, {"a": finding("major")})
        self.assertIn("grew from 0 to 1", reason)
        self.assertIn("new major finding", reason)

    def test_a_none_open_falls_back_to_the_findings_map_instead_of_raising(self):
        prior = {"decision": "rework", "open": None, "findings": {"a": finding("minor")}}
        reason, _survived = Promoter.review_convergence(prior, {"a": finding("major")})
        self.assertIn("worsened", reason)      # a restatement, not a newcomer: the open count stayed at 1

    def test_a_non_dict_open_degrades_to_an_empty_set_instead_of_raising(self):
        prior = {"decision": "rework", "open": ["a"], "findings": {"a": finding("minor")}}
        reason, _survived = Promoter.review_convergence(prior, {"a": finding("major")})
        self.assertIn("grew from 0 to 1", reason)

    def test_a_non_dict_record_degrades_to_an_empty_set(self):
        self.assertEqual(Promoter.previous_open_set(["not", "a", "record"]), {})


class FinishRejectedResetTests(unittest.TestCase):
    """The reject record's reset is completed on merge re-entry, and a committed rework is never discarded.

    resolve_conflict persists the reject record, projects the rework and only then resets the worktree. A crash
    in that window left a rescheduled task whose branch still sat on the rejected head, so the rework re-met the
    same conflict every merge until the round cap parked it.
    """

    def run_reset(self, head, conflict, reset_refuses=False, rev_parse_refuses=False):
        events, calls = [], []

        def fake_git(tree, *args):
            a = [str(x) for x in args]
            calls.append(a)
            if a[0] == "rev-parse":
                if rev_parse_refuses:
                    raise Refused("rev-parse refused")
                return head
            if a[0] == "reset" and reset_refuses:
                raise Refused("reset refused")
            return "SHA0"

        p = promoter()
        p.log = lambda event, **kw: events.append(event)
        p.git = fake_git
        p.finish_rejected_reset("/wt", {"merge_conflict": conflict})
        return events, calls

    def test_a_worktree_still_on_the_rejected_head_is_reset_on_reentry(self):
        events, calls = self.run_reset("OURS0", {"outcome": "rejected", "rejected_head": "OURS0",
                                                 "theirs": "THEIRS0"})
        self.assertIn(["reset", "--hard", "THEIRS0"], calls)
        self.assertIn("implement.merge_conflict_reset_resumed", events)

    def test_a_missing_theirs_resets_to_origin_main(self):
        _events, calls = self.run_reset("OURS0", {"outcome": "rejected", "rejected_head": "OURS0"})
        self.assertIn(["reset", "--hard", "origin/main"], calls)

    def test_a_rework_that_already_committed_is_never_discarded(self):
        events, calls = self.run_reset("REWORK1", {"outcome": "rejected", "rejected_head": "OURS0",
                                                   "theirs": "THEIRS0"})
        self.assertFalse([a for a in calls if a[0] == "reset"])
        self.assertNotIn("implement.merge_conflict_reset_resumed", events)

    def test_a_record_without_the_rejected_outcome_is_a_no_op(self):
        events, calls = self.run_reset("OURS0", {"rejected_head": "OURS0", "theirs": "THEIRS0"})
        self.assertEqual(calls, [])
        self.assertEqual(events, [])

    def test_a_refused_reset_is_logged_not_raised(self):
        events, _calls = self.run_reset("OURS0", {"outcome": "rejected", "rejected_head": "OURS0",
                                                  "theirs": "THEIRS0"}, reset_refuses=True)
        self.assertIn("implement.merge_conflict_reset_failed", events)
        self.assertNotIn("implement.merge_conflict_reset_resumed", events)

    def test_a_refused_rev_parse_is_logged_not_raised(self):
        # The head probe can refuse too (a missing worktree): the reset is skipped and the failure logged, so a
        # merge re-entry reports the reason instead of raising out of the step.
        events, calls = self.run_reset("OURS0", {"outcome": "rejected", "rejected_head": "OURS0",
                                                 "theirs": "THEIRS0"}, rev_parse_refuses=True)
        self.assertIn("implement.merge_conflict_reset_failed", events)
        self.assertFalse([a for a in calls if a[0] == "reset"])

    def test_the_merge_reentry_resets_before_integrating_main(self):
        store = FakeStore()
        p = promoter(store)
        t = item("merge", ["sofa:q-pull-request", "sofa:next-merge"])
        t["title"], t["description"] = "T", "d"
        t["metadata"]["sofa"]["impl"] = {
            "pull_request": {"number": 9, "branch": "sofa/task-sofa-1", "opened": True}, "base": "BASE0",
            "merge_conflict": {"outcome": "rejected", "rejected_head": "OURS0", "theirs": "THEIRS0",
                               "paths": ["src/sofa/x.py"]}}
        order = []
        p.pull_request_state = lambda number: {"merged": False, "state": "open"}
        p.tree_exists = lambda m: True
        p.tree_of = lambda m: "/wt"
        p.comment = lambda number, body: None
        p.log = lambda event, **kw: None
        p.git = lambda tree, *a: "OURS0" if [str(x) for x in a] == ["rev-parse", "HEAD"] else "SHA0"
        p.finish_rejected_reset = lambda tree, impl: order.append("reset")
        p.integrate_main = lambda tree: order.append("integrate") or (False, [])
        p.run_checks = lambda tree: {"passed": True}
        p.merge_pull_request = lambda task, number: True
        p.refresh_main = lambda: None
        p.cleanup = lambda m: None
        p.close_item = lambda *a, **kw: None
        self.assertEqual(p.merge(t, t["metadata"]["sofa"]), "closed-successful")
        self.assertEqual(order, ["reset", "integrate"])


class RejectedHeadSurvivabilityTests(unittest.TestCase):
    """C6: nothing in the rework/publication path clears impl.merge_conflict.rejected_head
    before a successful publish. The merge re-entry fixture carries a reject record; every
    case below forces a FAILED publish exit and asserts the record survives it, so a wrong
    change that consumes the record after the pending reset (or before the checks) fails
    here instead of silently dropping the durable recovery state."""

    def rejected_reentry(self):
        # Self-contained fixture: MergeConflictTests.worker reads self.fake_git, and this class
        # does not inherit it (the previous attempt raised AttributeError here). Everything the
        # re-entry path touches is stubbed locally: git, tree lookup, forge state, logging.
        store, log = FakeStore(), {}
        p = promoter(store)
        t = item("merge", ["sofa:q-pull-request", "sofa:next-merge"])
        t["title"], t["description"] = "T", "d"
        m = t["metadata"]["sofa"]
        m["impl"] = {"pull_request": {"number": 9, "branch": "sofa/task-sofa-1", "opened": True},
                     "base": "BASE0",
                     "merge_conflict": {"outcome": "rejected", "rejected_head": "OURS0",
                                        "theirs": "THEIRS0", "paths": ["src/sofa/x.py"], "round": 1}}
        p.pull_request_state = lambda number: {"merged": False, "state": "open"}
        p.tree_exists = lambda mm: True
        p.tree_of = lambda mm: "/wt"
        p.comment = lambda number, body: None
        p.log = lambda event, **kw: log.setdefault("logs", []).append(event)
        # The worktree still sits on the rejected head, so finish_rejected_reset runs its
        # reset --hard onto THEIRS0; every other git call answers a plain sha.
        p.git = lambda tree, *a: "OURS0" if [str(x) for x in a] == ["rev-parse", "HEAD"] else "SHA0"
        p.integrate_main = lambda tree: (False, [])
        return p, t, m

    def test_a_failed_publish_after_the_reset_keeps_the_rejected_record(self):
        # Checks fail on the re-entry: the task returns to implement and the reject record
        # must still name the rejected head, outcome and the main tip that was tried.
        p, t, m = self.rejected_reentry()
        p.run_checks = lambda tree: {"passed": False}
        self.assertEqual(p.merge(t, m), "implement")
        mc = m["impl"]["merge_conflict"]
        self.assertEqual(mc.get("outcome"), "rejected")
        self.assertEqual(mc.get("rejected_head"), "OURS0")
        self.assertEqual(mc.get("theirs"), "THEIRS0")
        self.assertEqual(mc.get("paths"), ["src/sofa/x.py"])
        self.assertEqual(mc.get("round"), 1)

    def test_a_refused_forge_merge_keeps_the_rejected_record(self):
        # Same contract on the refusal exit: a clean local trial merge keeps the generic
        # rework route, and the reject record must survive it untouched.
        p, t, m = self.rejected_reentry()
        p.run_checks = lambda tree: {"passed": True}
        p.merge_pull_request = lambda task, number: False
        p.trial_merge_conflicts = lambda tree: []
        self.assertEqual(p.merge(t, m), "implement")
        mc = m["impl"]["merge_conflict"]
        self.assertEqual(mc.get("outcome"), "rejected")
        self.assertEqual(mc.get("rejected_head"), "OURS0")
        self.assertEqual(mc.get("round"), 1)


class TestFileStubPins(unittest.TestCase):
    """C7/C9 content pins: the push_branch stubs the promote suite relies on stay intact,
    and the profile's unit-tests command stays the unfiltered discovery that runs this
    module. Reading the test file itself keeps the pin beside what it protects."""

    def test_the_push_branch_stubs_of_the_promote_suite_stay_intact(self):
        source = Path(__file__).read_text(encoding="utf-8")
        recording = "        p.push_branch = lambda tree, im: " + 'pushed.append(im["impl"]["branch"])'
        no_op = "        p.push_branch = lambda tree, im: " + "None"
        self.assertGreaterEqual(source.count(recording), 3)
        self.assertGreaterEqual(source.count(no_op), 6)

    def test_the_full_suite_command_stays_the_unfiltered_project_check(self):
        profile = (Path(__file__).resolve().parents[2] / "config" / "process"
                   / "process.sofa.yaml").read_text(encoding="utf-8")
        self.assertIn("discover -s tests -t . -p 'test_*.py'", profile)
        self.assertIn("name: unit-tests", profile)


class SequentialFanoutGuardTests(unittest.TestCase):
    """C6: one review step keeps at most one verifier turn in flight.

    promote.py:139-143 loops the perspectives sequentially. The guard stubs model_turn, counts
    calls in flight across 8 perspectives and fails if a wrong change fans the turns out
    concurrently (a thread pool over the same loop) so several verifier turns overlap."""

    def test_8_perspectives_run_at_most_one_verifier_turn_in_flight(self):
        import time
        p = promoter()
        names = ["perspective-%d" % i for i in range(8)]
        p.perspectives = lambda m: (names, 3)              # the risk tables select 8 reviewers
        inflight, started, max_inflight = [], [], 0

        def model_turn(task, step, context, **kwargs):
            nonlocal max_inflight
            inflight.append(context["assigned_perspective"])
            max_inflight = max(max_inflight, len(inflight))
            started.append(context["assigned_perspective"])
            time.sleep(0.03)      # widen the window so a concurrent caller must land in it
            inflight.pop()
            return {"verdict": "LGTM", "change_risk": "low", "evidence": "x", "findings": []}, "run"

        p.model_turn = model_turn
        p.finalize = lambda run, out: None
        p.tree_of = lambda m: "/wt"
        p.git = lambda tree, *args: "HEAD0"
        p.diff_base = lambda tree, base, head: base or "EMPTY"
        p.log = lambda event, **kw: None
        p.comment = lambda number, body: None
        t = item("adversarial-review", ["sofa:q-pull-request", "sofa:next-adversarial-review"])
        t["title"], t["description"] = "T", "d"
        self.assertEqual(p.validate(t), "merge")    # an all-LGTM round still routes to merge
        self.assertEqual(started, names)     # every perspective got its turn, in declared order
        self.assertEqual(max_inflight, 1,
                         "promote.py:139-143 must run the perspective turns one at a time")


class ReviewInventoryRevisionTests(unittest.TestCase):
    """C2: the review context carries the revision its test inventory was collected from, beside the
    inventory list, so a reviewer can tell a stale snapshot from a fresh collection."""

    def review_context(self, impl):
        p = promoter()
        seen = []

        def model_turn(task, step, context, **kw):
            seen.append(context)
            return {"verdict": "LGTM", "change_risk": "low", "evidence": "x", "findings": []}, "run"

        p.model_turn = model_turn
        p.finalize = lambda run, out: None
        p.tree_of = lambda m: "/wt"
        p.git = lambda tree, *args: "HEAD0"
        p.diff_base = lambda tree, base, head: base or "EMPTY"
        p.log = lambda event, **kw: None
        p.comment = lambda number, body: None
        t = item("adversarial-review", ["sofa:q-pull-request", "sofa:next-adversarial-review"])
        t["title"], t["description"] = "T", "d"
        m = t["metadata"]["sofa"]
        m["impl"] = dict(impl, base="BASE0")
        self.assertEqual(p.review(t, m), "merge")          # an all-LGTM round still routes to merge
        self.assertTrue(seen)
        return seen[0]

    def test_review_context_carries_the_collecting_revision_beside_the_inventory(self):
        # Promoter.review collects fresh at the tree under review; the revision travels beside the list and
        # names the same collection, never a protection-time impl snapshot that would read as stale.
        ctx = self.review_context({"test_inventory": ["tests/sofa/test_promote.py"],
                                   "test_inventory_revision": "REV42"})
        # The fixture's git double answers every rev-parse with "HEAD0"; the revision travels beside the
        # freshly collected inventory, never the cached impl snapshot's REV42.
        self.assertEqual(ctx["test_inventory"], [])
        self.assertEqual(ctx.get("test_inventory_revision"), "HEAD0")

    def test_a_missing_inventory_revision_defaults_to_empty(self):
        ctx = self.review_context({"test_inventory": ["tests/sofa/test_promote.py"]})
        self.assertEqual(ctx.get("test_inventory_revision"), "HEAD0")

    def test_an_explicit_null_inventory_revision_is_an_empty_string_not_none(self):
        # A record written with "test_inventory_revision": null still hands the reviewer the fresh
        # collection's revision text to compare; None would read as a revision that exists and merely
        # disagrees with the inventory list.
        ctx = self.review_context({"test_inventory": ["tests/sofa/test_promote.py"],
                                   "test_inventory_revision": None})
        self.assertEqual(ctx.get("test_inventory_revision"), "HEAD0")

    def test_review_context_forwards_guard_proofs_and_guard_rejections(self):
        # C8: the review context must carry the executed guard proofs AND the refused guard
        # rejections beside the guards list; a context that drops either key leaves the reviewer
        # judging protection from an incomplete packet, so both are pinned here.
        ctx = self.review_context({"guard_proofs": [{"criterion": "C8", "proof": "pass"}],
                                   "guard_rejections": [{"case": "stale_case", "reason": "stale-old"}]})
        self.assertEqual(ctx.get("guard_proofs"), [{"criterion": "C8", "proof": "pass"}])
        self.assertEqual(ctx.get("guard_rejections"), [{"case": "stale_case", "reason": "stale-old"}])

    def test_an_accepted_review_clears_stale_rework_findings(self):
        p = promoter()
        p.perspectives = lambda m: (["p"], 1)
        p.model_turn = lambda task, step, context, **kw: (
            {"verdict": "LGTM", "change_risk": "low", "evidence": "x", "findings": []}, "run")
        p.finalize = lambda run, out: None
        p.tree_of = lambda m: "/wt"
        p.git = lambda tree, *args: "HEAD0"
        p.diff_base = lambda tree, base, head: base or "EMPTY"
        p.log = lambda event, **kw: None
        p.comment = lambda number, body: None
        t = item("adversarial-review", ["sofa:q-pull-request", "sofa:next-adversarial-review"])
        t["title"], t["description"] = "T", "d"
        m = t["metadata"]["sofa"]
        m["impl"] = {"base": "BASE0", "review_findings_to_address": {"old": finding("major")}, "polish": {}}
        self.assertEqual(p.review(t, m), "merge")
        # Explicit nulls are the RFC 7386 delete signal persisted to the store.
        self.assertIsNone(m["impl"].get("review_findings_to_address"))
        self.assertIsNone(m["impl"].get("polish"))


class ReanchorUnitTests(unittest.TestCase):
    def test_no_tree_leaves_the_finding_alone(self):
        findings = {"a": finding("minor")}
        self.assertIs(reanchor(findings, None, "HEAD0"), findings)

    def test_a_location_is_clamped_to_the_head_file(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        (Path(tmp.name) / "src").mkdir()
        (Path(tmp.name) / "src" / "a.py").write_text("one\ntwo\nthree\n", encoding="utf-8")
        out = reanchor({"a": {**finding("minor"), "location": "src/a.py:9"}}, tmp.name, "HEAD0")
        self.assertEqual(out["a"]["head_location"], "src/a.py:3")
        self.assertEqual(out["a"]["head_revision"], "HEAD0")
        self.assertEqual(out["a"]["location"], "src/a.py:9")   # the reviewer's text is preserved

    def test_no_head_still_anchors_without_a_revision(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        (Path(tmp.name) / "src").mkdir()
        (Path(tmp.name) / "src" / "a.py").write_text("one\ntwo\n", encoding="utf-8")
        out = reanchor({"a": {**finding("minor"), "location": "src/a.py:2"}}, tmp.name, None)
        self.assertEqual(out["a"]["head_location"], "src/a.py:2")
        self.assertNotIn("head_revision", out["a"])

    def test_a_path_only_location_stays_a_bare_path(self):
        # The reviewer wrote no line, so none is invented: head_location keeps the whole-file path and the
        # revision is still stamped. A ':1' here misdirects the implementer to line 1 of a whole-file finding.
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        (Path(tmp.name) / "src").mkdir()
        (Path(tmp.name) / "src" / "a.py").write_text("one\ntwo\nthree\n", encoding="utf-8")
        out = reanchor({"a": {**finding("minor"), "location": "src/a.py"}}, tmp.name, "HEAD0")
        self.assertEqual(out["a"]["head_location"], "src/a.py")
        self.assertEqual(out["a"]["head_revision"], "HEAD0")

    def test_a_range_end_is_clamped_to_the_head_file(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        (Path(tmp.name) / "src").mkdir()
        (Path(tmp.name) / "src" / "a.py").write_text("one\ntwo\nthree\n", encoding="utf-8")
        out = reanchor({"a": {**finding("minor"), "location": "src/a.py:9-12"}}, tmp.name, "HEAD0")
        self.assertEqual(out["a"]["head_location"], "src/a.py:3-3")

    def test_a_file_gone_at_head_drops_the_stale_line(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        out = reanchor({"a": {**finding("minor"), "location": "src/a.py:9"}}, tmp.name, "HEAD0")
        self.assertEqual(out["a"]["head_location"], "src/a.py")
        self.assertEqual(out["a"]["head_revision"], "HEAD0")

    def test_an_unreadable_head_file_degrades_to_the_bare_path(self):
        # The read guard: a statable but unreadable head file must degrade to the path-only form with the
        # revision still stamped, never abort the dispatch with a propagating error.
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        (Path(tmp.name) / "src").mkdir()
        target = Path(tmp.name) / "src" / "a.py"
        target.write_text("one\ntwo\nthree\n", encoding="utf-8")
        real = Path.read_text

        def deny(self, *a, **kw):
            if self == target:
                raise PermissionError("denied")
            return real(self, *a, **kw)

        with patch.object(Path, "read_text", deny):
            out = reanchor({"a": {**finding("minor"), "location": "src/a.py:9"}}, tmp.name, "HEAD0")
        self.assertEqual(out["a"]["head_location"], "src/a.py")
        self.assertEqual(out["a"]["head_revision"], "HEAD0")

    def test_a_malformed_location_degrades_instead_of_raising(self):
        # A NUL in the path makes the stat raise ValueError on the path layer; the anchor must degrade like any
        # unreadable file rather than crash the rework, polish or review-context assembly.
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        out = reanchor({"a": {**finding("minor"), "location": "src/a\x00.py:2"}}, tmp.name, "HEAD0")
        self.assertEqual(out["a"]["head_location"], "src/a\x00.py")
        self.assertEqual(out["a"]["head_revision"], "HEAD0")


class ReanchorRefusalBranchTests(unittest.TestCase):
    """The probe's refusal branches, executed: absolute, traversal and symlinked locations.

    Each case names a file that exists and is readable, so removing its guard clamps the line to that file's
    own count; the bare-path assertion is what goes red, which is the regression this covers.
    """

    def test_an_absolute_location_degrades_to_the_bare_path(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        absolute = Path(tmp.name) / "abs.py"
        absolute.write_text("one\ntwo\n", encoding="utf-8")
        out = reanchor({"a": {**finding("minor"), "location": str(absolute) + ":9"}}, tmp.name, "HEAD0")
        self.assertEqual(out["a"]["head_location"], str(absolute))
        self.assertEqual(out["a"]["head_revision"], "HEAD0")

    def test_a_traversal_location_degrades_to_the_bare_path(self):
        # The traversal resolves back inside the tree, so only the path guard refuses it; without that guard the
        # probe reads src/a.py through 'src/../src/a.py' and stamps a clamped line.
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        (Path(tmp.name) / "src").mkdir()
        (Path(tmp.name) / "src" / "a.py").write_text("one\ntwo\nthree\n", encoding="utf-8")
        out = reanchor({"a": {**finding("minor"), "location": "src/../src/a.py:9"}}, tmp.name, "HEAD0")
        self.assertEqual(out["a"]["head_location"], "src/../src/a.py")
        self.assertEqual(out["a"]["head_revision"], "HEAD0")

    def test_a_symlinked_location_degrades_to_the_bare_path(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        (Path(tmp.name) / "src").mkdir()
        target = Path(tmp.name) / "src" / "real.py"
        target.write_text("one\ntwo\nthree\n", encoding="utf-8")
        (Path(tmp.name) / "src" / "a.py").symlink_to(target)
        out = reanchor({"a": {**finding("minor"), "location": "src/a.py:9"}}, tmp.name, "HEAD0")
        self.assertEqual(out["a"]["head_location"], "src/a.py")
        self.assertEqual(out["a"]["head_revision"], "HEAD0")


class GateCauseTests(unittest.TestCase):
    def test_gate_records_cause_newcomers_and_legacy_default(self):
        import inspect

        previous = {"decision": "rework", "open": {"a": finding("minor")}}
        open_findings = {"a": finding("minor"), "b": finding("major"), "c": finding("critical")}
        reason, _survived = Promoter.review_convergence(previous, open_findings)
        self.assertIn("grew from 1 to 3", reason)
        self.assertIn("new critical finding", reason)

        store = FakeStore()
        p = promoter(store)
        p.log = lambda event, **kw: None
        t = item("adversarial-review", ["sofa:q-pull-request", "sofa:next-adversarial-review"])
        m = t["metadata"]["sofa"]
        with patch("sofa.promote.open_decision") as open_gate:
            p.open_gate(t, m, "Review needs a human decision", "run-1")
        self.assertEqual(open_gate.call_args.kwargs.get("step"), "adversarial-review")

        from sofa.decisions import open_decision
        self.assertEqual(inspect.signature(open_decision).parameters["step"].default, "unknown")


class ReviewEscalationRefereeTests(unittest.TestCase):
    def test_review_escalation_goes_through_referee_first(self):
        store = FakeStore()
        p = promoter(store)
        p.log = lambda event, **kw: None
        t = item("adversarial-review", ["sofa:q-pull-request", "sofa:next-adversarial-review"])
        m = t["metadata"]["sofa"]
        m.setdefault("impl", {})
        self.assertEqual(p.escalate_review(t, m, "Review needs a human decision",
                                           "run-1", "finding survived two rework rounds",
                                           "review_escalation"), "referee")
        self.assertEqual(m["impl"]["referee_request"]["kind"], "review_escalation")
        updates = [c for c in store.calls if c["op"] == "update"]
        self.assertIn("sofa:next-referee", updates[0]["add"])
        self.assertNotIn("sofa:waiting", updates[0]["add"])


class ReworkGatePersistenceTests(unittest.TestCase):
    """A capped rework opens a human gate and keeps the branch, PR and worktree intact."""

    def capped_item(self):
        t = item("adversarial-review", ["sofa:q-pull-request", "sofa:next-adversarial-review"])
        m = t["metadata"]["sofa"]
        m["assessment"] = {"change_risk": "low"}
        m["impl"] = {"corrections": 4, "tree": "/tmp/sofa-tree", "branch": "sofa/task-sofa-1"}
        return t, m

    def test_a_refused_gate_projection_keeps_the_worktree_for_intact_retry(self):
        p = promoter(FakeStore())
        p.log = lambda event, **kw: None
        p.request_referee = lambda *a, **kw: False
        p.cleanup = lambda *a, **kw: self.fail("cleanup must not run while opening the operator gate")

        def refuse(task, m, nxt, **kw):
            raise Refused("HTTP Error 405")

        p.project_validate = refuse
        t, m = self.capped_item()
        with self.assertRaises(Refused):
            p.send_to_rework(t, m, "review rejected: major x")
        self.assertEqual(m["impl"]["tree"], "/tmp/sofa-tree")
        self.assertEqual(m["decision"]["state"], "waiting")

    def test_a_capped_rework_goes_through_referee_first(self):
        store = FakeStore()
        p = promoter(store)
        p.log = lambda event, **kw: None
        p.abandon_pull_request = lambda *a: self.fail("a capped task keeps its pull request")
        p.cleanup = lambda m: self.fail("a capped task keeps its worktree")
        t, m = self.capped_item()
        self.assertEqual(p.send_to_rework(t, m, "review rejected: major x"), "referee")
        updates = [c for c in store.calls if c["op"] == "update"]
        self.assertIn("sofa:q-ready-for-implementation", updates[0]["add"])
        self.assertIn("sofa:next-referee", updates[0]["add"])
        self.assertNotIn("sofa:waiting", updates[0]["add"])
        self.assertNotIn("sofa:q-failed-work", updates[0]["add"])
        self.assertEqual(m["next_step"], "referee")
        self.assertEqual(m["impl"]["referee_request"]["kind"], "rework_limit")

    def test_a_repeated_rework_question_opens_a_human_gate_without_cleaning_the_tree(self):
        from sofa.implement import referee_question
        store = FakeStore()
        p = promoter(store)
        p.log = lambda event, **kw: None
        p.abandon_pull_request = lambda *a: self.fail("a gated task keeps its pull request")
        p.cleanup = lambda m: self.fail("a gated task keeps its worktree")
        t, m = self.capped_item()
        reason = "Rework correction limit 2 reached: review rejected: major x"
        m["impl"]["referee_questions"] = [referee_question(
            {"kind": "rework_limit", "reason": reason, "resume": "implement"})]
        self.assertEqual(p.send_to_rework(t, m, "review rejected: major x"), "human-gate")
        updates = [c for c in store.calls if c["op"] == "update"]
        self.assertIn("sofa:waiting", updates[0]["add"])
        self.assertNotIn("sofa:q-failed-work", updates[0]["add"])
        self.assertEqual(m["next_step"], "human-gate")
        self.assertEqual(m["decision"]["state"], "waiting")
        self.assertEqual(m["decision"]["queue"], "ready-for-implementation")
        self.assertEqual(m["decision"]["resume"], "implement")
        self.assertIn("Rework correction limit 2 reached", m["decision"]["question"])
        self.assertEqual(m["impl"]["tree"], "/tmp/sofa-tree")


class ReworkReanchorTests(unittest.TestCase):
    """C6: the rework/polish dispatch hands the implementer head-anchored findings."""

    def dispatch(self, impl, polish=False):
        store = FakeStore()
        p = promoter(store)
        p.log = lambda event, **kw: None
        p.cleanup = lambda m: None
        captured = {}

        def project_validate(task, m, nxt, **kw):
            captured["next"] = nxt
            captured["findings"] = m["impl"].get("review_findings_to_address")
            return nxt

        p.project_validate = project_validate
        t = item("adversarial-review", ["sofa:q-pull-request", "sofa:next-adversarial-review"])
        m = t["metadata"]["sofa"]
        m["assessment"] = {"change_risk": "low"}
        m["impl"] = dict(impl)
        step = p.send_to_polish(t, m) if polish else p.send_to_rework(t, m, "review rejected: major x")
        return step, captured

    def test_rework_dispatch_writes_head_anchored_findings_before_implement(self):
        impl = {"base": "BASE0", "head": "HEAD0",
                "review_findings_to_address": {"sig": {**finding("major"), "location": "src/a.py:2"}}}
        with patch("sofa.promote.reanchor",
                   lambda f, tree=None, head=None: {k: dict(v, head_location="src/a.py:2")
                                                    for k, v in f.items()}):
            step, captured = self.dispatch(impl)
        self.assertEqual(step, "implement")
        self.assertEqual(captured["findings"]["sig"]["head_location"], "src/a.py:2")

    def test_rework_skips_reanchor_when_the_finding_dict_is_empty(self):
        with patch("sofa.promote.reanchor", side_effect=AssertionError("reanchor called")):
            step, captured = self.dispatch({"base": "BASE0", "head": "HEAD0"})
        self.assertEqual(step, "implement")
        self.assertIsNone(captured["findings"])

    def test_polish_dispatch_also_anchors_the_findings(self):
        impl = {"base": "BASE0", "head": "HEAD0",
                "adversarial_review": {"open": {"a": finding("minor")}}}
        with patch("sofa.promote.reanchor",
                   lambda f, tree=None, head=None: {k: dict(v, head_location="src/a.py:2")
                                                    for k, v in f.items()}):
            step, captured = self.dispatch(impl, polish=True)
        self.assertEqual(step, "implement")
        self.assertEqual(captured["findings"]["a"]["head_location"], "src/a.py:2")


class StaleGuardReportTests(unittest.TestCase):
    """C8: a guard whose mutation preimage is absent at head is marked stale with the head
    excerpt, a guard whose preimage is present is not, and the review report names each
    stale guard as 'stale against <head sha>' so a reader sees which head it was declared at."""

    def test_stale_guards_marked_against_head_in_the_review_report(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        (Path(tmp.name) / "src").mkdir()
        (Path(tmp.name) / "src" / "a.py").write_text("KEEPME\n", encoding="utf-8")
        store = FakeStore()
        p = promoter(store)
        p.tree_of = lambda m: tmp.name
        p.diff_base = lambda tree, base, head: base or "EMPTY"
        p.git = lambda tree, *args: "HEAD9" if args[:1] == ("rev-parse",) else "SHA0"
        p.log = lambda event, **kw: None
        bodies = []
        p.comment = lambda number, body: bodies.append(body)

        def model_turn(task, step, context, **kw):
            return {"verdict": "LGTM", "change_risk": "low", "evidence": "x", "findings": []}, "run-1"

        p.model_turn = model_turn
        p.finalize = lambda run, out: None
        t = item("adversarial-review", ["sofa:q-pull-request", "sofa:next-adversarial-review"])
        t["title"], t["description"] = "T", "d"
        m = t["metadata"]["sofa"]
        m["impl"] = {"base": "BASE0", "pull_request": {"number": 9}, "guards": [
            {"criterion": "C8", "case": "GoneCase", "path": "tests/sofa/test_promote.py",
             "mutation": {"path": "src/sofa/gone.py", "old": "ABSENT", "new": "x"}},
            {"criterion": "C8", "case": "HereCase", "path": "tests/sofa/test_promote.py",
             "mutation": {"path": "src/a.py", "old": "KEEPME", "new": "x"}}]}
        self.assertEqual(p.review(t, m), "merge")
        guards = m["impl"]["guards"]
        gone = next(g for g in guards if g["case"] == "GoneCase")
        here = next(g for g in guards if g["case"] == "HereCase")
        self.assertIs(gone.get("stale"), True)            # absent preimage: stale=true
        self.assertTrue(gone.get("head_excerpt"))        # ...and the head lines to copy
        self.assertNotIn("stale", here)                   # present preimage: no stale mark
        body = "\n".join(bodies)
        self.assertIn("stale against", body)
        self.assertIn("HEAD9", body)                      # the head the guard is stale against
        self.assertIn("GoneCase", body)
        self.assertNotIn("HereCase", body)                # a fresh guard is never marked stale

    def test_unexecutable_or_unsafe_mutations_pass_through_unannotated(self):
        # The skip branch the docstring promises: a guard with no executable {path,old,new} mutation, or one
        # whose path is absolute/traversal-shaped, carries nothing to check here and is returned unmarked (and
        # without touching the filesystem), never wrongly annotated stale.
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        (root / "src").mkdir()
        (root / "src" / "a.py").write_text("KEEPME\n", encoding="utf-8")
        p = promoter(FakeStore())
        guards = [
            "not a record",
            {"criterion": "C8", "case": "NoMutation"},
            {"criterion": "C8", "case": "ProseMutation", "mutation": "replace the call"},
            {"criterion": "C8", "case": "NoPath", "mutation": {"old": "ABSENT", "new": "x"}},
            {"criterion": "C8", "case": "NoOld", "mutation": {"path": "src/a.py", "old": "", "new": "x"}},
            {"criterion": "C8", "case": "Absolute",
             "mutation": {"path": str(root / "src" / "a.py"), "old": "ABSENT", "new": "x"}},
            {"criterion": "C8", "case": "Traversal",
             "mutation": {"path": "../src/a.py", "old": "ABSENT", "new": "x"}},
        ]
        out = p.stale_guards_at_head(guards, tmp.name, "HEAD9")
        self.assertEqual(out[0], "not a record")
        self.assertEqual([g["case"] for g in out[1:]],
                         ["NoMutation", "ProseMutation", "NoPath", "NoOld", "Absolute", "Traversal"])
        for guard in out[1:]:
            self.assertNotIn("stale", guard)
            self.assertNotIn("head_excerpt", guard)
            self.assertNotIn("stale_against", guard)

    def test_missing_unreadable_and_empty_targets_carry_the_right_note(self):
        # Each new error/skip branch is pinned by its own note: a missing target and an unreadable one are
        # stale with 'no readable', a readable-but-empty one says 'no content in' (not a false unreadable
        # claim), and none of them raises out of Promoter.review.
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        (root / "src").mkdir()
        (root / "src" / "empty.py").write_text("", encoding="utf-8")
        (root / "src" / "a.py").write_text("KEEPME\n", encoding="utf-8")
        p = promoter(FakeStore())
        missing = {"criterion": "C8", "case": "Missing",
                   "mutation": {"path": "src/missing.py", "old": "ABSENT", "new": "x"}}
        empty = {"criterion": "C8", "case": "Empty",
                 "mutation": {"path": "src/empty.py", "old": "ABSENT", "new": "x"}}
        out = p.stale_guards_at_head([missing, empty], tmp.name, "HEAD9")
        self.assertIs(out[0].get("stale"), True)
        self.assertIn("no readable `src/missing.py` at head HEAD9", out[0]["head_excerpt"])
        self.assertEqual(out[0]["stale_against"], "HEAD9")
        self.assertIs(out[1].get("stale"), True)
        self.assertIn("no content in `src/empty.py` at head HEAD9", out[1]["head_excerpt"])
        target = root / "src" / "a.py"
        real_read = Path.read_text

        def deny(self, *args, **kwargs):
            if self == target:
                raise PermissionError("denied")
            return real_read(self, *args, **kwargs)

        with patch.object(Path, "read_text", deny):
            out = p.stale_guards_at_head([{"criterion": "C8", "case": "Denied",
                                           "mutation": {"path": "src/a.py", "old": "ABSENT", "new": "x"}}],
                                         tmp.name, "HEAD9")
        self.assertIs(out[0].get("stale"), True)
        self.assertIn("no readable `src/a.py` at head HEAD9", out[0]["head_excerpt"])


class ReworkDispatchExecutedTests(unittest.TestCase):
    """The executed dispatch wrapper: a head read from the worktree, and a refused head read tolerated."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        (Path(self.tmp.name) / "src").mkdir()
        (Path(self.tmp.name) / "src" / "a.py").write_text("one\ntwo\nthree\n", encoding="utf-8")

    def dispatch(self, p, impl, findings):
        captured = {}

        def project_validate(task, m, nxt, **kw):
            captured["next"] = nxt
            captured["findings"] = m["impl"].get("review_findings_to_address")
            return nxt

        p.project_validate = project_validate
        p.log = lambda event, **kw: None
        p.cleanup = lambda m: None
        t = item("adversarial-review", ["sofa:q-pull-request", "sofa:next-adversarial-review"])
        m = t["metadata"]["sofa"]
        m["assessment"] = {"change_risk": "low"}
        m["impl"] = dict(impl, review_findings_to_address=findings)
        return p.send_to_rework(t, m, "review rejected: major x"), captured

    def test_a_missing_head_is_read_from_the_worktree(self):
        p = promoter(FakeStore())
        p.git = lambda tree, *args: "HEAD2" if args[:1] == ("rev-parse",) else "SHA0"
        step, captured = self.dispatch(p, {"base": "BASE0", "tree": self.tmp.name},
                                       {"sig": {**finding("major"), "location": "src/a.py:2"}})
        self.assertEqual(step, "implement")
        self.assertEqual(captured["findings"]["sig"]["head_location"], "src/a.py:2")
        self.assertEqual(captured["findings"]["sig"]["head_revision"], "HEAD2")

    def test_refused_rev_parse_falls_back_to_tree_clamped_locations(self):
        # The wrapper's `except Refused: head = None` branch: a tree-only record whose rev-parse fails must
        # still dispatch, with tree-clamped locations and no revision stamp. Without this case a mutation that
        # lets Refused propagate out of send_to_rework stays green.
        p = promoter(FakeStore())

        def git(tree, *args):
            if args[:1] == ("rev-parse",):
                raise Refused("rev-parse refused")
            return "SHA0"

        p.git = git
        step, captured = self.dispatch(p, {"base": "BASE0", "tree": self.tmp.name},
                                       {"sig": {**finding("major"), "location": "src/a.py:2"}})
        self.assertEqual(step, "implement")
        self.assertEqual(captured["findings"]["sig"]["head_location"], "src/a.py:2")
        self.assertNotIn("head_revision", captured["findings"]["sig"])

    def test_refused_rev_parse_still_clamps_the_line_to_the_tree(self):
        # The refused branch must hand over a TREE-clamped location, not the reviewer's raw line. The sibling
        # case uses 'src/a.py:2', which the tree already holds, so a fallback that dropped the tree (reanchor
        # with tree=None returning the findings untouched) would still fail there only on the missing key. Here
        # the reviewer's line is past the file's 3 lines: only a fallback that still passes the tree can clamp
        # it, so a lost tree in the except branch is red.
        p = promoter(FakeStore())

        def git(tree, *args):
            if args[:1] == ("rev-parse",):
                raise Refused("rev-parse refused")
            return "SHA0"

        p.git = git
        step, captured = self.dispatch(p, {"base": "BASE0", "tree": self.tmp.name},
                                       {"sig": {**finding("major"), "location": "src/a.py:99"}})
        self.assertEqual(step, "implement")
        self.assertEqual(captured["findings"]["sig"]["head_location"], "src/a.py:3")
        self.assertEqual(captured["findings"]["sig"]["location"], "src/a.py:99")   # reviewer text preserved
        self.assertNotIn("head_revision", captured["findings"]["sig"])


class ReviewPreviousFindingsTests(unittest.TestCase):
    """C7: reviewers see the previous round's findings anchored at head."""

    def test_previous_findings_reach_reviewers_head_anchored(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        (Path(tmp.name) / "src").mkdir()
        (Path(tmp.name) / "src" / "a.py").write_text("one\ntwo\n", encoding="utf-8")
        store = FakeStore()
        p = promoter(store)
        p.tree_of = lambda m: tmp.name
        p.git = lambda tree, *args: "HEAD0" if args[:1] == ("rev-parse",) else "SHA0"
        p.diff_base = lambda tree, base, head: base or "EMPTY"
        p.log = lambda event, **kw: None
        p.comment = lambda number, body: None
        seen = []

        def model_turn(task, step, context, **kw):
            seen.append(context)
            return report("LGTM", []), "run-1"

        p.model_turn = model_turn
        p.finalize = lambda run, out: None
        t = item("adversarial-review", ["sofa:q-pull-request", "sofa:next-adversarial-review"])
        t["title"], t["description"] = "T", "d"
        m = t["metadata"]["sofa"]
        m["impl"] = {"base": "BASE0", "pull_request": {"number": 9},
                     "adversarial_review": {"decision": "rework",
                                            "open": {"sig": {**finding("minor"), "location": "src/a.py:9"}}}}
        self.assertEqual(p.validate(t), "merge")
        previous = seen[0]["previous_findings"]
        self.assertEqual(previous["sig"]["head_location"], "src/a.py:2")
        self.assertEqual(previous["sig"]["head_revision"], "HEAD0")
        self.assertEqual(previous["sig"]["location"], "src/a.py:9")


class PolishDispatchReanchorTests(unittest.TestCase):
    """Promise: send_to_polish hands the implementer head-anchored findings through the real reanchor.

    The sibling ReworkReanchorTests case stamps head_location through an input-agnostic stub, so a revert of
    send_to_polish to the unanchored mapping still passes it. This case stubs nothing: the real reanchor runs
    against a temporary tree, so a skipped anchoring call fails here on its own.
    """

    def test_polish_dispatch_writes_head_anchored_findings(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        (Path(tmp.name) / "src").mkdir()
        (Path(tmp.name) / "src" / "a.py").write_text("one\ntwo\nthree\n", encoding="utf-8")
        store = FakeStore()
        p = promoter(store)
        p.log = lambda event, **kw: None
        captured = {}

        def project_validate(task, m, nxt, **kw):
            captured["findings"] = m["impl"].get("review_findings_to_address")
            return nxt

        p.project_validate = project_validate
        t = item("adversarial-review", ["sofa:q-pull-request", "sofa:next-adversarial-review"])
        m = t["metadata"]["sofa"]
        m["assessment"] = {"change_risk": "low"}
        m["impl"] = {"base": "BASE0", "head": "HEAD0", "tree": tmp.name,
                     "adversarial_review": {"open": {"a": {**finding("minor"), "location": "src/a.py:9"}}}}
        self.assertEqual(p.send_to_polish(t, m), "implement")
        self.assertEqual(captured["findings"]["a"]["head_location"], "src/a.py:3")
        self.assertEqual(captured["findings"]["a"]["head_revision"], "HEAD0")


class PromptClauseUnchangedGuardTests(unittest.TestCase):
    """Promise: the rework prompt clause (implement.py:419 touchpoint) stays unchanged.

    The rework turn must keep being told to answer with `resolved` per finding; a rewrite of the clause that
    silently drops that response contract is the wrong change this case pins.
    """

    def test_the_rework_prompt_clause_still_demands_resolved_lines(self):
        import inspect
        from sofa.implement import Worker
        src = inspect.getsource(Worker.model_turn)
        self.assertIn("include `resolved`: a map", src)
        self.assertIn("Address every finding", src)


class ScopeByBaseTests(unittest.TestCase):
    def test_absent_finding_moves_in_scope_and_reworks(self):
        store = FakeStore()
        w = promoter(store)
        w.probe_base = lambda finding, base: "absent"
        events = []
        w.log = lambda event, **kw: events.append((event, kw))
        raw = {**finding("major", "pre-existing-unrelated"),
               "location": "src/sofa/gone.py:12", "symbol": "target"}
        in_scope, out, probes = w.scope_by_base({"sig": raw}, "a" * 40)
        self.assertEqual(out, {})
        self.assertEqual(probes, {"sig": "absent"})
        moved = in_scope["sig"]
        self.assertEqual(moved["attribution"], "introduced")
        self.assertEqual(moved["reclassified_from"], "pre-existing-unrelated")
        self.assertEqual(moved["status"], "open")
        self.assertEqual(w.route_review(in_scope, ["LGTM"]), "rework")
        self.assertEqual(store.calls, [])
        event, payload = events[-1]
        self.assertEqual(event, "implement.review_base_probe")
        self.assertEqual((payload["signature"], payload["path"], payload["symbol"]),
                         ("sig", "src/sofa/gone.py", "target"))
        self.assertEqual(payload["result"], "absent")
        self.assertEqual(payload["base"], "a" * 40)

    def test_present_finding_stays_out_of_scope_and_files_once(self):
        store = FakeStore()
        w = promoter(store)
        w.probe_base = lambda finding, base: "present"
        raw = {**finding("minor", "pre-existing-unrelated"),
               "location": "src/sofa/only_base.py:3", "symbol": "target"}
        in_scope, out, probes = w.scope_by_base({"sig": raw}, "b" * 40)
        self.assertEqual(in_scope, {})
        self.assertEqual(set(out), {"sig"})
        self.assertEqual(probes, {"sig": "present"})
        m = {"impl": {"base": "b" * 40, "pull_request": {"number": 7}}}
        with patch("sofa.project_config.load_workflow", return_value=({}, {"profile": "mvp"}, {})):
            with patch("sofa.profile.load_profile",
                       return_value=({"source": {"path": "src/sofa/x.py"}}, {})):
                saved = w.file_followup({"id": "sofa-1", "title": "T"}, m, "sig", out["sig"])
        created = [c for c in store.calls if c["op"] == "create"]
        self.assertEqual(len(created), 1)
        self.assertEqual(created[0]["external_ref"], "sofa:review-finding:sig")
        self.assertEqual(saved["id"], "sofa-new")


class BaseProbeTests(unittest.TestCase):
    def repo_with_base(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        repo = Path(tmp.name)

        def git(*args):
            return subprocess.run(["git", "-C", str(repo), *args], check=True,
                                  capture_output=True, text=True).stdout.strip()

        git("init", "-q")
        (repo / "src" / "sofa").mkdir(parents=True)
        (repo / "src" / "sofa" / "x.py").write_text("def target():\n    pass\n", encoding="utf-8")
        git("add", "-A")
        git("-c", "user.name=T", "-c", "user.email=t@example.com", "commit", "-q", "-m", "base")
        base = git("rev-parse", "HEAD")
        (repo / "src" / "sofa" / "x.py").unlink()
        git("add", "-A")
        git("-c", "user.name=T", "-c", "user.email=t@example.com", "commit", "-q", "-m", "head")
        return repo, base, git("rev-parse", "HEAD")

    def test_probe_reads_the_reviewed_base_not_the_worktree(self):
        repo, base, head = self.repo_with_base()
        w = Promoter(str(repo), ".", FakeStore(), None, OP, {}, {}, {}, "stamp", "x", None)
        raw = {**finding("minor", "pre-existing-unrelated"),
               "location": "src/sofa/x.py:1", "symbol": "target"}
        # x.py is already deleted in the worktree, so 'present' at base proves the probe reads the reviewed
        # revision and not the working tree.
        self.assertEqual(w.probe_base(raw, base), "present")
        self.assertEqual(w.probe_base({**raw, "symbol": "missing"}, base), "absent")
        # No head on this worker, so a refused base lookup proves neither a rename nor a new file: both a
        # path deleted at the probed revision and one that never existed there answer 'unprobed'.
        self.assertEqual(w.probe_base(raw, head), "unprobed")
        self.assertEqual(w.probe_base({**raw, "location": "src/sofa/nope.py"}, base), "unprobed")
        self.assertEqual(w.probe_base(raw, "not-a-sha"), "unprobed")

    def test_review_records_the_base_and_probe_result(self):
        store = FakeStore()
        p = promoter(store)
        events = []
        p.tree_of = lambda m: "/wt"
        p.diff_base = lambda tree, base, head: base

        def git(tree, *args):
            a = [str(x) for x in args]
            if a[0] == "rev-parse":
                return "HEAD1"
            if a[0] == "diff":
                return ""
            return ""

        p.git = git
        raw = {**finding("major", "pre-existing-unrelated"),
               "location": "src/sofa/gone.py:12", "symbol": "target"}
        p.model_turn = lambda task, step, context, **kw: (
            {"verdict": "LGTM", "change_risk": "low", "evidence": "x", "findings": [raw]}, "run-1")
        p.finalize = lambda run, out: None
        p.probe_base = lambda finding, base: "absent"
        p.log = lambda event, **kw: events.append((event, kw))
        p.comment = lambda number, body: None
        p.send_to_rework = lambda task, m, reason: "implement"
        t = item("adversarial-review", ["sofa:q-pull-request", "sofa:next-adversarial-review"])
        t["title"], t["description"] = "T", "d"
        m = {"impl": {"base": "a" * 40}}
        self.assertEqual(p.review(t, m), "implement")
        review = m["impl"]["adversarial_review"]
        self.assertEqual(review["base"], "a" * 40)
        self.assertEqual(list(review["base_probes"].values()), ["absent"])
        probe_events = [kw for event, kw in events if event == "implement.review_base_probe"]
        self.assertEqual(len(probe_events), 1)
        for key in ("signature", "location", "path", "symbol", "result", "base"):
            self.assertIn(key, probe_events[0])
        self.assertEqual(probe_events[0]["result"], "absent")
        text = p.review_report(m, "rework")
        self.assertIn("a" * 40, text)
        self.assertIn("absent", text)
        self.assertFalse([c for c in store.calls if c["op"] == "create"])

    def test_filed_followup_records_base_head_and_probe_provenance(self):
        # C5: a filed follow-up keeps reviewed-base provenance. source.revision and
        # origin.base_revision equal impl['base'], origin.head_revision is the head the
        # review was taken at (never the base), and the body states the base revision
        # and the probe result. Red at baseline: the pending change has not landed, so
        # this guard is the sensor the implement step is measured against.
        store = FakeStore()
        p = promoter(store)
        p.tree_of = lambda m: "/wt"
        p.diff_base = lambda tree, base, head: base

        def git(tree, *args):
            a = [str(x) for x in args]
            if a[0] == "rev-parse":
                return "HEAD9"
            return ""

        p.git = git
        raw = {**finding("minor", "pre-existing-unrelated"),
               "location": "src/sofa/x.py:1", "symbol": "target"}
        p.model_turn = lambda task, step, context, **kw: (
            {"verdict": "LGTM", "change_risk": "low", "evidence": "x", "findings": [raw]}, "run-1")
        p.finalize = lambda run, out: None
        p.probe_base = lambda finding, base: "present"
        p.log = lambda event, **kw: None
        p.comment = lambda number, body: None
        p.project_validate = lambda task, m, nxt, **kw: nxt or "parked"
        t = item("adversarial-review", ["sofa:q-pull-request", "sofa:next-adversarial-review"])
        t["title"], t["description"] = "T", "d"
        m = {"impl": {"base": "a" * 40}}
        with patch("sofa.project_config.load_workflow", return_value=({}, {"profile": "mvp"}, {})):
            with patch("sofa.profile.load_profile", return_value=({"source": {"path": "src/sofa/x.py"}}, {})):
                self.assertEqual(p.review(t, m), "merge")
        created = next(c for c in store.calls if c["op"] == "create")
        sofa_meta = created["metadata"]["sofa"]
        self.assertEqual(sofa_meta["source"]["revision"], "a" * 40)
        self.assertEqual(sofa_meta["origin"]["base_revision"], "a" * 40)
        self.assertEqual(sofa_meta["origin"]["head_revision"], "HEAD9")
        self.assertIn("base revision: " + "a" * 40, created["description"])
        self.assertIn("base probe: present", created["description"])

    def test_a_filing_without_a_measured_probe_states_unprobed(self):
        # C5, review finding d936064c: the probe line's honest fallback is pinned. A follow-up filed from a
        # context that measured no probe (no entry for its signature in _review_probes) must say
        # 'base probe: unprobed' instead of claiming a presence no probe established. Red at baseline:
        # dropping the `or "unprobed"` fallback would render 'base probe: None' and fail here.
        store = FakeStore()
        w = promoter(store)
        task = {"id": "sofa-1", "title": "T"}
        m = {"impl": {"base": "c" * 40, "pull_request": {"number": 7}}}
        follow = {**finding("minor", "pre-existing-unrelated"), "location": "src/sofa/x.py",
                  "fix": "Repair the cited file"}
        with patch("sofa.project_config.load_workflow", return_value=({}, {"profile": "mvp"}, {})):
            with patch("sofa.profile.load_profile", return_value=({"source": {"path": "src/sofa/x.py"}}, {})):
                w.file_followup(task, m, "sig", follow)
        created = next(c for c in store.calls if c["op"] == "create")
        self.assertIn("base probe: unprobed", created["description"])
        self.assertIn("base revision: " + "c" * 40, created["description"])


class RouteSplitTests(unittest.TestCase):
    def test_decide_keeps_the_four_way_route_after_the_route_split(self):
        w = promoter()
        self.assertEqual(w.decide({"p": report("LGTM", [])}, ["p"])[0], "accept")
        self.assertEqual(w.decide({"p": report("LGTM", [finding("minor")])}, ["p"])[0], "polish")
        self.assertEqual(w.decide({"p": report("LGTM", [finding("major")])}, ["p"])[0], "rework")
        self.assertEqual(w.decide({"p": report("reject", [finding("critical")])}, ["p"])[0], "gate")
        self.assertEqual(w.decide({"p": report("reject", [finding("minor")])}, ["p"])[0], "rework")


class RerouteGuardTests(unittest.TestCase):
    def test_a_review_with_no_absent_probe_keeps_the_decide_outcome(self):
        p = promoter(FakeStore())
        p.tree_of = lambda m: "/wt"
        p.diff_base = lambda tree, base, head: base

        def git(tree, *args):
            return "HEAD1" if [str(x) for x in args][0] == "rev-parse" else ""

        p.git = git
        p.probe_base = lambda finding, base: "present"
        p.file_followup = lambda task, m, key, f: {"id": "sofa-x"}
        p.comment = lambda number, body: None
        p.finalize = lambda run, out: None
        p.log = lambda event, **kw: None
        p.project_validate = lambda task, m, nxt, **kw: nxt or "parked"
        raw = {**finding("minor", "pre-existing-unrelated"),
               "location": "src/sofa/only_base.py:3", "symbol": "target"}
        p.model_turn = lambda task, step, context, **kw: (
            {"verdict": "LGTM", "change_risk": "low", "evidence": "x", "findings": [raw]}, "run-1")
        calls = []
        original = p.route_review
        p.route_review = lambda in_scope, verdicts: calls.append(in_scope) or original(in_scope, verdicts)
        t = item("adversarial-review", ["sofa:q-pull-request", "sofa:next-adversarial-review"])
        t["title"], t["description"] = "T", "d"
        m = {"impl": {"base": "a" * 40}}
        self.assertEqual(p.review(t, m), "merge")
        self.assertEqual(len(calls), 1)                      # decide's route only, no re-route
        review = m["impl"]["adversarial_review"]
        self.assertEqual(review["decision"], "accept")
        self.assertEqual(list(review["base_probes"].values()), ["present"])


class RenamedPathProbeTests(unittest.TestCase):
    def test_a_renamed_path_is_probed_at_the_base_path_it_came_from(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        repo = Path(tmp.name)

        def git(*args):
            return subprocess.run(["git", "-C", str(repo), *args], check=True,
                                  capture_output=True, text=True).stdout.strip()

        git("init", "-q")
        (repo / "src" / "sofa").mkdir(parents=True)
        (repo / "src" / "sofa" / "old.py").write_text("def target():\n    pass\n", encoding="utf-8")
        git("add", "-A")
        git("-c", "user.name=T", "-c", "user.email=t@example.com", "commit", "-q", "-m", "base")
        base = git("rev-parse", "HEAD")
        git("mv", "src/sofa/old.py", "src/sofa/new.py")
        git("-c", "user.name=T", "-c", "user.email=t@example.com", "commit", "-q", "-m", "rename")
        head = git("rev-parse", "HEAD")
        w = Promoter(str(repo), ".", FakeStore(), None, OP, {}, {}, {}, "stamp", "x", None)
        raw = {**finding("minor", "pre-existing-unrelated"),
               "location": "src/sofa/new.py:1", "symbol": "target"}
        self.assertEqual(w.probe_base(raw, base), "unprobed")  # no head: uncertainty stays out of scope
        w._review_head = head
        self.assertEqual(w.probe_base(raw, base), "present")
        self.assertEqual(w.probe_base({**raw, "symbol": "missing"}, base), "absent")


class UnprobedScopeTests(unittest.TestCase):
    def test_an_unprobed_finding_stays_out_of_scope_and_files_once(self):
        store = FakeStore()
        w = promoter(store)
        w.probe_base = lambda finding, base: "unprobed"
        w.log = lambda event, **kw: None
        raw = {**finding("major", "pre-existing-unrelated"),
               "location": "src/sofa/x.py:1", "symbol": "target"}
        in_scope, out, probes = w.scope_by_base({"sig": raw}, "c" * 40)
        self.assertEqual(in_scope, {})
        self.assertEqual(set(out), {"sig"})
        self.assertEqual(probes, {"sig": "unprobed"})
        m = {"impl": {"base": "c" * 40, "pull_request": {"number": 7}}}
        with patch("sofa.project_config.load_workflow", return_value=({}, {"profile": "mvp"}, {})):
            with patch("sofa.profile.load_profile",
                       return_value=({"source": {"path": "src/sofa/x.py"}}, {})):
                w.file_followup({"id": "sofa-1", "title": "T"}, m, "sig", out["sig"])
        created = [c for c in store.calls if c["op"] == "create"]
        self.assertEqual(len(created), 1)
        self.assertEqual(created[0]["external_ref"], "sofa:review-finding:sig")


class EmptyBlobProbeTests(unittest.TestCase):
    def test_an_empty_base_blob_and_a_free_text_location_are_unprobed(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        repo = Path(tmp.name)

        def git(*args):
            return subprocess.run(["git", "-C", str(repo), *args], check=True,
                                  capture_output=True, text=True).stdout.strip()

        git("init", "-q")
        (repo / "src" / "sofa").mkdir(parents=True)
        (repo / "src" / "sofa" / "empty.py").write_text("", encoding="utf-8")
        git("add", "-A")
        git("-c", "user.name=T", "-c", "user.email=t@example.com", "commit", "-q", "-m", "base")
        base = git("rev-parse", "HEAD")
        w = Promoter(str(repo), ".", FakeStore(), None, OP, {}, {}, {}, "stamp", "x", None)
        raw = {**finding("minor", "pre-existing-unrelated"),
               "location": "src/sofa/empty.py:1", "symbol": "target"}
        self.assertEqual(w.probe_base(raw, base), "unprobed")
        self.assertEqual(w.probe_base({**raw, "location": "line 12 of promote"}, base), "unprobed")


class ProbeRefusalTests(unittest.TestCase):
    def test_a_refused_base_object_probe_is_unprobed(self):
        # A valid 40-hex base the review repository cannot read proves nothing: the Refused handling degrades
        # to 'unprobed' so the finding stays out_of_scope and is filed once, never moved in scope.
        w = promoter()

        def git(tree, *args):
            raise Refused("cat-file refused")

        w.git = git
        raw = {**finding("major", "pre-existing-unrelated"),
               "location": "src/sofa/x.py:1", "symbol": "target"}
        self.assertEqual(w.probe_base(raw, "a" * 40), "unprobed")

    def test_a_wrapped_symbol_is_trimmed_before_the_probe(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        repo = Path(tmp.name)

        def git(*args):
            return subprocess.run(["git", "-C", str(repo), *args], check=True,
                                  capture_output=True, text=True).stdout.strip()

        git("init", "-q")
        (repo / "src" / "sofa").mkdir(parents=True)
        (repo / "src" / "sofa" / "x.py").write_text("def target():\n    pass\n", encoding="utf-8")
        git("add", "-A")
        git("-c", "user.name=T", "-c", "user.email=t@example.com", "commit", "-q", "-m", "base")
        base = git("rev-parse", "HEAD")
        w = Promoter(str(repo), ".", FakeStore(), None, OP, {}, {}, {}, "stamp", "x", None)
        raw = {**finding("minor", "pre-existing-unrelated"),
               "location": "src/sofa/x.py:1", "symbol": "`target`"}
        self.assertEqual(w.finding_symbol(raw), "target")
        self.assertEqual(w.probe_base(raw, base), "present")   # a wrapped token stays out_of_scope


class RouteMappingTests(unittest.TestCase):
    def test_route_reads_a_verdict_mappings_values(self):
        w = promoter()
        minor = {**finding("minor"), "status": "open"}
        self.assertEqual(w.route_review({"k": minor}, {"p": "blocked"}), "gate")
        self.assertEqual(w.route_review({"k": minor}, {"p": "reject"}), "rework")
        self.assertEqual(w.route_review({"k": minor}, {"p": "LGTM"}), "polish")
        self.assertEqual(w.route_review({}, {"p": "blocked"}), "gate")
        self.assertEqual(w.route_review({}, {"p": "LGTM"}), "accept")

    def test_promoter_model_route_is_not_shadowed_by_review_routing(self):
        # Worker.model_turn calls self.route(step, meta) before inference; Promoter's review router must stay
        # named route_review so risk-audit and every other promoted model step can resolve their route.
        from sofa.implement import Worker
        w = promoter()
        self.assertIs(Promoter.route, Worker.route)
        self.assertEqual(w.route("risk-audit")["model"], OP["verifier_model"])


class StricterOutcomeTests(unittest.TestCase):
    def test_a_recomputed_route_never_weakens_the_decided_outcome(self):
        # decide() adds nothing beyond route(), and the probe-triggered re-route runs the same computation over a
        # superset of the findings. Keeping the stricter outcome states that invariant directly, so a blocked
        # verdict or a critical finding survives the recomputation instead of being downgraded by it.
        w = promoter()
        self.assertEqual(w.stricter("gate", "rework"), "gate")
        self.assertEqual(w.stricter("rework", "gate"), "gate")
        self.assertEqual(w.stricter("accept", "rework"), "rework")
        self.assertEqual(w.stricter("polish", "accept"), "polish")
        self.assertEqual(w.stricter("polish", "polish"), "polish")


class ParkAbandonTests(unittest.TestCase):
    """Done criteria c4/c5: the shared park points abandon the task's open pull request
    with the park reason before the store update, and never touch the forge when nothing
    was opened. Written from the documented contract, red until implement lands."""

    @staticmethod
    def with_forge(store):
        p = promoter(store)
        p.remote = lambda: {"host": "h", "owner": "o", "repo": "r"}
        p.forge_token = lambda: "t"
        return p

    def test_parking_closes_the_open_pull_request_and_comments_the_reason(self):
        import sofa.forge as forge_module
        from sofa.implement import Worker
        reason = "review needs a human decision"
        events = []

        class ParkStore(FakeStore):
            def __init__(self, tag):
                super().__init__()
                self.tag = tag

            def update(self, *args, **kwargs):
                events.append(("store", self.tag))
                return super().update(*args, **kwargs)

        def record(*args, **kwargs):
            events.append(("forge", args[0], args[2] if len(args) > 2 else None))
            return {}, None

        p = self.with_forge(ParkStore("promoter"))
        t = item("adversarial-review", ["sofa:q-pull-request"])
        m = t["metadata"]["sofa"]
        m["park_reason"] = reason
        m["impl"] = {"pr_reconcile": {"head": "OLD0"},
                     "pull_request": {"number": 9, "branch": "sofa/task-sofa-1", "opened": True}}
        # The worker path's fixture is built before w, so each side reads in the order it is used.
        task = {"id": "sofa-2", "labels": ["sofa:q-ready-for-implementation", "sofa:next-implement"],
                "metadata": {"sofa": {"next_step": "implement", "park_reason": reason,
                                      "impl": {"pr_reconcile": {"head": "OLD1"},
                                               "pull_request": {"number": 8, "opened": True}}}}}
        w = Worker.__new__(Worker)
        w.remote = lambda: {"host": "h", "owner": "o", "repo": "r"}
        w.forge_token = lambda: "t"
        w.store = ParkStore("worker")
        w.log = lambda *a, **k: None
        with patch.object(forge_module, "local_json", side_effect=record):
            self.assertEqual(p.project_validate(t, m, None, parked=True), "parked")
            self.assertEqual(w.project(task, task["metadata"]["sofa"], None, parked=True), "parked")
        comment = next((e for e in events if e[0] == "forge" and str(e[1]).endswith("/issues/9/comments")
                        and isinstance(e[2], dict) and reason in str(e[2].get("body"))), None)
        close = next((e for e in events if e[0] == "forge" and "/pulls/9" in str(e[1])
                      and isinstance(e[2], dict) and e[2] == {"state": "closed"}), None)
        self.assertIsNotNone(comment, "the park must comment the park_reason on the pull request")
        self.assertIsNotNone(close, "the park must close the pull request with state=closed")
        self.assertLess(events.index(comment), events.index(close),
                        "the reason comment goes first, then the close PATCH")
        self.assertTrue(m["impl"]["pull_request"].get("abandoned"),
                        "the park must record impl.pull_request.abandoned")
        self.assertTrue(task["metadata"]["sofa"]["impl"]["pull_request"].get("abandoned"),
                        "the worker park records the same abandoned marker")
        self.assertNotIn("pr_reconcile", m["impl"],
                         "a parked task drops the seeded pr_reconcile marker")
        self.assertNotIn("pr_reconcile", task["metadata"]["sofa"]["impl"],
                         "the worker park drops the seeded pr_reconcile marker too")
        for number, tag in ((9, "promoter"), (8, "worker")):
            pr_forges = [i for i, e in enumerate(events)
                         if e[0] == "forge" and ("/pulls/%d" % number in str(e[1])
                                                 or "/issues/%d" % number in str(e[1]))]
            self.assertTrue(pr_forges, "park with pull request #%d must reach the forge" % number)
            self.assertLess(max(pr_forges), events.index(("store", tag)),
                            "pull request #%d is abandoned before the %s store update" % (number, tag))

    def test_park_without_a_pull_request_is_a_noop(self):
        import sofa.forge as forge_module
        from sofa.implement import Worker
        events = []

        def record(*args, **kwargs):
            events.append(("forge", args[0]))
            return {}, None

        store = FakeStore()
        p = self.with_forge(store)
        t = item("adversarial-review", ["sofa:q-pull-request"])
        m = t["metadata"]["sofa"]
        m["park_reason"] = "planning parked"
        m["impl"] = {"pr_reconcile": {"head": "OLD0"}}
        with patch.object(forge_module, "local_json", side_effect=record):
            self.assertEqual(p.project_validate(t, m, None, parked=True), "parked")
            task = {"id": "sofa-2", "labels": ["sofa:q-ready-for-implementation", "sofa:next-implement"],
                    "metadata": {"sofa": {"next_step": "implement", "park_reason": "planning parked",
                                          "impl": {"pr_reconcile": {"head": "OLD1"}}}}}
            w = Worker.__new__(Worker)
            w.remote = lambda: {"host": "h", "owner": "o", "repo": "r"}
            w.forge_token = lambda: "t"
            w.store = FakeStore()
            w.log = lambda *a, **k: None
            self.assertEqual(w.project(task, task["metadata"]["sofa"], None, parked=True), "parked")
        self.assertEqual(events, [], "a park without an opened pull request must make no forge call")
        self.assertEqual(m["next_step"], "parked")
        self.assertIn("sofa:q-failed-work", store.calls[-1]["add"])
        self.assertNotIn("pr_reconcile", m["impl"], "the seeded reconcile marker is removed on the park")
        self.assertNotIn("pr_reconcile", task["metadata"]["sofa"]["impl"],
                         "the worker park removes the seeded reconcile marker too")


class RefreshMainTests(unittest.TestCase):
    """refresh_main recovers a store-only local commit, and never hides a real divergence."""

    class Helper:
        SCOPE = ["store/"]

        def __init__(self, error=None):
            self.synced = []
            self.error = error

        def sync(self, repo):
            self.synced.append(repo)
            if self.error:
                raise self.error

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.calls = []
        self.events = []
        self.merge_failures = 1
        self.diff_text = "store/notes.txt\n"
        self.ahead = "1"
        self.p = promoter()
        self.p.repo = self.tmp.name
        self.p.log = lambda event, **kw: self.events.append((event, kw))

        def git(tree, *args):
            a = [str(x) for x in args]
            self.calls.append(a)
            if "fetch" in a:
                return ""
            if a[0] == "merge" and "--ff-only" in a:
                if self.merge_failures:
                    self.merge_failures -= 1
                    raise Refused("Not possible to fast-forward")
                return ""
            if a[0] == "rev-list":
                return self.ahead
            if a[0] == "diff":
                return self.diff_text
            if a[0] == "rev-parse" and "--git-path" in a:
                return str(Path(self.tmp.name) / "absent")
            return ""

        self.p.git = git

    def refresh(self, helper):
        with patch("sofa.promote.importlib.import_module", return_value=helper):
            self.p.refresh_main()

    def failures(self):
        return [e for e in self.events if e[0] == "merge.main_refresh_failed"]

    def test_store_only_local_commit_syncs_once_then_fast_forwards(self):
        helper = self.Helper()
        self.refresh(helper)
        self.assertEqual(helper.synced, [self.tmp.name])
        merges = [a for a in self.calls if a[0] == "merge" and "--ff-only" in a]
        self.assertEqual(len(merges), 2)
        self.assertEqual(self.failures(), [])
        diff_calls = [a for a in self.calls if a[0] == "diff"]
        self.assertTrue(diff_calls)
        self.assertTrue(all("--no-renames" in a for a in diff_calls))

    def test_the_scope_diff_is_three_dot_from_the_merge_base(self):
        # A two-dot diff also lists origin/main's own paths, so merged non-store work would block a
        # store-only recovery. Three-dot reads only the local commits' changes.
        helper = self.Helper()
        self.refresh(helper)
        diffs = [a for a in self.calls if a[0] == "diff"]
        self.assertTrue(diffs)
        for a in diffs:
            self.assertIn("origin/main...HEAD", a)
            self.assertNotIn("origin/main..HEAD", a)

    def test_store_only_ahead_reads_real_git_output(self):
        # Real git output: the count probe and the three-dot scope diff, not a fake's hash text.
        repo = Path(self.tmp.name)

        def git(*args):
            return subprocess.run(["git", "-C", str(repo), *args], check=True,
                                  capture_output=True, text=True).stdout

        git("init", "-q")
        (repo / "store").mkdir()
        (repo / "store" / "notes.txt").write_text("base\n", encoding="utf-8")
        git("add", "-A")
        git("-c", "user.name=T", "-c", "user.email=t@example.com", "commit", "-q", "-m", "base")
        git("update-ref", "refs/remotes/origin/main", git("rev-parse", "HEAD").strip())
        (repo / "store" / "notes.txt").write_text("local\n", encoding="utf-8")
        git("add", "-A")
        git("-c", "user.name=T", "-c", "user.email=t@example.com", "commit", "-q", "-m", "store")
        w = Promoter(str(repo), ".", FakeStore(), None, OP, {}, {}, {}, "stamp", "x", None)
        self.assertTrue(w.store_only_ahead(self.Helper()))
        (repo / "notes.txt").write_text("outside\n", encoding="utf-8")
        git("add", "-A")
        git("-c", "user.name=T", "-c", "user.email=t@example.com", "commit", "-q", "-m", "outside")
        self.assertFalse(w.store_only_ahead(self.Helper()))

    def test_non_store_local_commit_keeps_the_failure_and_skips_sync(self):
        helper = self.Helper()
        self.diff_text = "notes.txt\n"
        self.refresh(helper)
        self.assertEqual(helper.synced, [])
        failures = self.failures()
        self.assertEqual(len(failures), 1)
        self.assertIn("fast-forward", failures[0][1]["error"])

    def test_a_rename_source_outside_scope_keeps_the_failure_path(self):
        helper = self.Helper()
        self.diff_text = "notes.txt\nstore/notes.txt\n"
        self.refresh(helper)
        self.assertEqual(helper.synced, [])
        self.assertEqual(len(self.failures()), 1)

    def test_a_second_refusal_logs_and_returns(self):
        helper = self.Helper()
        self.merge_failures = 2
        self.refresh(helper)
        self.assertEqual(helper.synced, [self.tmp.name])
        self.assertEqual(len(self.failures()), 1)

    def test_a_sync_conflict_is_logged_not_raised(self):
        helper = self.Helper(error=RuntimeError("rebase conflict"))
        self.p.rebase_in_progress = lambda: True
        self.refresh(helper)
        self.assertEqual(helper.synced, [self.tmp.name])
        failures = self.failures()
        self.assertEqual(len(failures), 1)
        self.assertIn("rebase in progress", failures[0][1]["error"])

    def test_a_real_stopped_rebase_is_named_in_the_logged_error(self):
        # The probe itself must run: a stubbed rebase_in_progress proves only the hint's formatting.
        helper = self.Helper(error=RuntimeError("rebase conflict"))
        marker = Path(self.tmp.name) / "rebase-merge"
        marker.mkdir()
        base_git = self.p.git

        def git(tree, *args):
            a = [str(x) for x in args]
            if a[0] == "rev-parse" and "--git-path" in a:
                self.calls.append(a)
                return str(marker)
            return base_git(tree, *args)

        self.p.git = git
        self.refresh(helper)
        failures = self.failures()
        self.assertEqual(len(failures), 1)
        self.assertIn("rebase in progress", failures[0][1]["error"])

    def test_an_absent_helper_module_keeps_the_ordinary_failure(self):
        self.merge_failures = 1
        absent = ModuleNotFoundError("No module named 'sofa.store_commit'")
        absent.name = "sofa.store_commit"
        with patch("sofa.promote.importlib.import_module", side_effect=absent):
            self.p.refresh_main()
        self.assertEqual(len(self.failures()), 1)
        self.assertNotIn("merge.store_helper_import_failed", [e[0] for e in self.events])

    def test_a_broken_helper_import_is_named_in_its_own_event(self):
        self.merge_failures = 1
        with patch("sofa.promote.importlib.import_module", side_effect=ImportError("broken helper")):
            self.p.refresh_main()
        events = [e for e in self.events if e[0] == "merge.store_helper_import_failed"]
        self.assertEqual(len(events), 1)
        self.assertIn("broken helper", events[0][1]["error"])

    def test_no_local_commits_ahead_skips_sync_and_keeps_the_failure(self):
        helper = self.Helper()
        self.ahead = "0"
        self.refresh(helper)
        self.assertEqual(helper.synced, [])
        self.assertEqual(len(self.failures()), 1)

    def test_a_helper_without_a_sync_callable_keeps_the_ordinary_failure(self):
        # An in-tree helper that ships SCOPE but no sync() must not retry the merge: the recovery
        # is only the sync, so the single refusal keeps today's log-and-return behaviour.
        class ScopeOnly:
            SCOPE = ["store/"]

        self.refresh(ScopeOnly())
        merges = [a for a in self.calls if a[0] == "merge" and "--ff-only" in a]
        self.assertEqual(len(merges), 1)                 # no sync ran, so no second attempt
        failures = self.failures()
        self.assertEqual(len(failures), 1)
        self.assertIn("fast-forward", failures[0][1]["error"])
        self.assertEqual([e for e in self.events if e[0] == "merge.store_helper_import_failed"], [])

    def test_a_repo_relative_git_path_answer_is_anchored_to_the_checkout(self):
        # `git rev-parse --git-path` answers relative to git's own working directory - the checkout root -
        # while Path.exists() resolves against the process CWD, which is not the task checkout. The relative
        # answer must be anchored to self.repo, or the abort hint is silently dropped in production. The
        # existing real-probe case answers an absolute path, so it pinned only the hint's formatting.
        helper = self.Helper(error=RuntimeError("rebase conflict"))
        (Path(self.tmp.name) / "rebase-merge").mkdir()
        base_git = self.p.git

        def git(tree, *args):
            a = [str(x) for x in args]
            if a[0] == "rev-parse" and "--git-path" in a:
                self.calls.append(a)
                return "rebase-merge"                 # repo-root relative, as real git answers from the root
            return base_git(tree, *args)

        self.p.git = git
        self.refresh(helper)
        failures = self.failures()
        self.assertEqual(len(failures), 1)
        self.assertIn("rebase in progress", failures[0][1]["error"])

    def test_the_rebase_apply_marker_is_also_anchored_to_the_checkout(self):
        # The second loop name must be probed the same way: only rebase-apply exists, and only as a
        # repo-relative answer, so a fix that anchored just the first name leaves this red.
        helper = self.Helper(error=RuntimeError("rebase conflict"))
        (Path(self.tmp.name) / "rebase-apply").mkdir()
        base_git = self.p.git
        asked = []

        def git(tree, *args):
            a = [str(x) for x in args]
            if a[0] == "rev-parse" and "--git-path" in a:
                self.calls.append(a)
                asked.append(a[-1])
                return a[-1]                          # both answers are checkout-relative
            return base_git(tree, *args)

        self.p.git = git
        self.refresh(helper)
        failures = self.failures()
        self.assertEqual(len(failures), 1)
        self.assertIn("rebase in progress", failures[0][1]["error"])
        self.assertEqual(asked, ["rebase-merge", "rebase-apply"])


class DemandTiedAlreadyAddressedTests(unittest.TestCase):
    """C2: addressed marking is tied to the finding's own demand, never to guard proximity.

    A live guard's mutation path is one of the change's own source files, so a bare file match
    would silence every finding located there - including the finding that reports the defect.
    """

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        (root / "src" / "sofa").mkdir(parents=True)
        (root / "src" / "sofa" / "a.py").write_text("APPLIED\n", encoding="utf-8")
        self.worker = Promoter.__new__(Promoter)

    def guards(self):
        return [{"criterion": "c5", "case": "test_provided_signature_beats_a_64_hex_cause",
                 "path": "tests/sofa/test_delivery.py",
                 "mutation": {"path": "src/sofa/a.py", "old": "APPLIED", "new": "x"}}]

    def marked(self, found):
        return Promoter.mark_addressed_at_head(self.worker, found, self.guards(), self.tmp.name, "HEAD0")

    def test_an_unrelated_open_finding_in_a_guarded_file_stays_open(self):
        # The negative sensor: no guard/mutation demand and no criterion reference, so sharing the
        # live guard's file is not evidence and the finding keeps forcing rework.
        found = {**finding("major"), "location": "src/sofa/a.py:1", "status": "open",
                 "fix": "guard the empty case in src/sofa/a.py"}
        out = self.marked(found)
        self.assertEqual(finding_status(out), "open")
        self.assertNotIn("deduped", out)
        self.assertEqual(Promoter.route_review(self.worker, {"k": out}, {"p": "LGTM"}), "rework")

    def test_a_finding_that_only_names_the_guarded_case_in_prose_stays_open(self):
        found = {**finding("major"), "location": "src/sofa/a.py:1",
                 "fix": "make test_provided_signature_beats_a_64_hex_cause pass"}
        self.assertEqual(finding_status(self.marked(found)), "open")

    def test_an_explicit_reviewer_open_status_is_never_overwritten(self):
        found = {**finding("major"), "status": "open", "demands_guard": "c5"}
        out = self.marked(found)
        self.assertEqual(out.get("status"), "open")
        self.assertNotIn("deduped", out)

    def test_a_consumed_demanded_preimage_marks_addressed(self):
        # The demanded fix landed: its declared live guard exists and its preimage is gone at head.
        found = {**finding("major"), "demands_guard": "c5",
                 "mutation": {"path": "src/sofa/a.py", "old": "NOT-PRESENT", "new": "x"}}
        out = self.marked(found)
        self.assertEqual(finding_status(out), "addressed")
        self.assertTrue(out.get("deduped"))

    def test_a_consumed_preimage_without_a_declared_guard_stays_open(self):
        # A bare preimage is not a demand: only its declared live guard ties it to this finding.
        found = {**finding("major"), "mutation": {"path": "src/sofa/a.py", "old": "NOT-PRESENT",
                                                  "new": "x"}}
        self.assertEqual(finding_status(self.marked(found)), "open")

    def test_a_still_applying_demanded_preimage_stays_open(self):
        # The demanded fix was not applied: its preimage is still at head. The old stale_guards
        # reading of this state called it addressed, which is the inverted polarity this pins.
        found = {**finding("major"), "guard": {"path": "src/sofa/a.py", "old": "APPLIED", "new": "x"}}
        self.assertEqual(finding_status(self.marked(found)), "open")

    def test_a_missing_or_unreadable_demanded_target_stays_open(self):
        for path in ("src/sofa/gone.py", "../escape.py", "/etc/hostname"):
            with self.subTest(path=path):
                found = {**finding("major"), "mutation": {"path": path, "old": "APPLIED", "new": "x"}}
                self.assertEqual(finding_status(self.marked(found)), "open")

    def test_a_declared_criterion_marks_addressed_only_when_that_guard_is_live(self):
        self.assertEqual(finding_status(self.marked({**finding("major"), "demands_guard": "c5"})),
                         "addressed")
        self.assertEqual(finding_status(self.marked({**finding("major"), "demands_guard": "c9"})),
                         "open")
        stale = [{**g, "stale": True} for g in self.guards()]
        self.assertEqual(finding_status(Promoter.mark_addressed_at_head(
            self.worker, {**finding("major"), "demands_guard": "c5"}, stale, self.tmp.name, "HEAD0")),
            "open")


class StoredSignatureEchoContractTests(unittest.TestCase):
    """C1 boundary: a prior keyed before this change stays matched through the echo requirement.

    Stored keys were digested over raw text, so the canonical digest cannot recompute them. The
    reviewer contract requires a restatement to be reported under its original signature, and
    `finding_signature` honours a 64-hex stored key byte-exact, so a pre-change key keeps its own
    identity across the boundary instead of reading as a newcomer.
    """

    def test_the_reviewer_contract_requires_echoing_the_stored_signature(self):
        from sofa.delivery import DELIVERY_CONTRACTS

        contract = DELIVERY_CONTRACTS["adversarial-review"]
        self.assertIn("match each one you still see to its original signature", contract)
        self.assertIn("never a rephrased new one", contract)

    def test_an_echoed_stored_key_survives_the_canonical_digest(self):
        from sofa.delivery import review_result

        stored = {**finding("major"), "signature": "b" * 64, "cause": "b" * 64,
                  "location": "a.py reworded at head"}
        verdict, findings = review_result({"p": report("reject", [stored])}, ["p"])
        self.assertEqual(verdict, "reject")
        self.assertEqual(list(findings), ["b" * 64])


class IntegrateMainUntrackedStoreTests(unittest.TestCase):
    def test_untracked_store_snapshot_does_not_block_main_merge(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            remote = root / "remote.git"
            subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
            seed = root / "seed"
            seed.mkdir()
            subprocess.run(["git", "init", "-q", "-b", "main", str(seed)], check=True)
            for key, value in (("user.name", "T"), ("user.email", "t@example.com")):
                subprocess.run(["git", "-C", str(seed), "config", key, value], check=True)
            (seed / "src").mkdir()
            (seed / "src" / "base.py").write_text("base\n")
            subprocess.run(["git", "-C", str(seed), "add", "-A"], check=True)
            subprocess.run(["git", "-C", str(seed), "commit", "-q", "-m", "base"], check=True)
            subprocess.run(["git", "-C", str(seed), "remote", "add", "origin", str(remote)], check=True)
            subprocess.run(["git", "-C", str(seed), "push", "-q", "origin", "main"], check=True)

            task = root / "task"
            subprocess.run(["git", "clone", "-q", str(seed), str(task)], check=True)
            subprocess.run(["git", "-C", str(task), "checkout", "-q", "-b", "task"], check=True)
            for key, value in (("user.name", "T"), ("user.email", "t@example.com")):
                subprocess.run(["git", "-C", str(task), "config", key, value], check=True)
            (task / "src" / "task.py").write_text("task\n")
            subprocess.run(["git", "-C", str(task), "add", "-A"], check=True)
            subprocess.run(["git", "-C", str(task), "commit", "-q", "-m", "task"], check=True)
            (task / ".sofa" / "history").mkdir(parents=True)
            (task / ".sofa" / "history" / "item.jsonl").write_text("stale\n")
            (task / "keep.txt").write_text("keep\n")

            (seed / ".sofa" / "history").mkdir(parents=True)
            (seed / ".sofa" / "history" / "item.jsonl").write_text("main\n")
            (seed / "src" / "main.py").write_text("main\n")
            subprocess.run(["git", "-C", str(seed), "add", "-A"], check=True)
            subprocess.run(["git", "-C", str(seed), "commit", "-q", "-m", "main"], check=True)
            subprocess.run(["git", "-C", str(seed), "push", "-q", "origin", "main"], check=True)

            p = Promoter(str(task), ".", FakeStore(), None, OP, {}, {}, {}, "stamp", "x", None)
            changed, conflicts = p.integrate_main(str(task))
            self.assertEqual(conflicts, [])
            self.assertTrue(changed)
            self.assertEqual((task / ".sofa" / "history" / "item.jsonl").read_text(), "main\n")
            self.assertTrue((task / "src" / "main.py").is_file())
            self.assertTrue((task / "keep.txt").is_file())
            status = subprocess.check_output(["git", "-C", str(task), "status", "--porcelain"],
                                             text=True).strip()
            self.assertEqual(status, "?? keep.txt")

if __name__ == "__main__":
    unittest.main()
