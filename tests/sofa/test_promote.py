"""The validate-and-merge worker: perspective selection and the rework/merge/gate projection."""
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

from diwan import Refused
from sofa.promote import FINDING_KEYS, Promoter, finding_status, merge_refusal_transient, refusal_body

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
                           "set": set or {}, "priority": priority})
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


# c1 guard constant: the fresh conflict record writer (src/sofa/promote.py, merge()'s first-conflict
# branch) must write exactly these keys; a key it drops, renames or adds breaks every consumer of the
# record - the resolver turn, the round cap and a resumed run all read named keys.
CONFLICT_RECORD_KEYS = {"paths", "base", "ours", "theirs", "round"}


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
                if log.get("committed_resolution"):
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
                log["committed_resolution"] = True
                return "RESOLVED1"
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

    def test_resolved_conflict_reenters_review_not_merge(self):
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
        self.assertEqual(p.validate(t), "adversarial-review")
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
        self.assertIn("sofa:next-adversarial-review", labels)
        self.assertIn("sofa:q-pull-request", labels)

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
        self.assertEqual(p.validate(t), "adversarial-review")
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
        self.assertEqual(m["impl"]["merge_conflict"]["round"], 2)   # capped, not incremented again
        self.assertIn("merge conflict", m["park_reason"])
        self.assertIn("src/sofa/x.py", m["park_reason"])
        self.assertIn("sofa:q-failed-work", store.calls[-1]["add"])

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

    def test_unresolvable_conflict_rejects_and_reschedules_current_task(self):
        # c3: an unresolvable turn rejects and reschedules the SAME task. The worktree and its branch are
        # reset to origin/main (reset --hard covers both while the tree exists; a missing tree re-creates
        # it), the conflict record carries outcome 'rejected' with the rejected head and the hunk names,
        # and send_to_rework projects implement with priority 0 and corrections+1. Other tasks and main
        # refs are never touched: nothing is pushed anywhere.
        store, log = FakeStore(), {}
        p, t, m = self.conflicted(store, log)
        turns = []

        def model_turn(task, step, context, **kw):
            turns.append((step, context))
            return {"outcome": "unresolvable",
                    "note": "conflicting hunks in src/sofa/x.py cannot be reconciled here"}, "run-2"

        p.model_turn = model_turn
        p.finalize = lambda run, out: None
        pushed = []
        p.run_checks = lambda tree: {"passed": True}
        p.push_branch = lambda tree, im: pushed.append(im["impl"]["branch"])
        p.close_item = lambda *a, **kw: None
        p.merge_pull_request = lambda *a, **kw: True
        self.assertEqual(p.validate(t), "implement")
        self.assertEqual(m["next_step"], "implement")
        self.assertEqual(len(turns), 1)                              # exactly one resolver turn
        self.assertEqual(turns[0][0], "merge-conflict")
        # The resolver is actually offered the new outcome: without it the reject branch is unreachable
        # dead code and every unresolvable conflict falls back into paid rework cycling.
        self.assertEqual(turns[0][1]["outcomes"], ["resolved", "rework", "unresolvable"])
        self.assertIn("unresolvable", turns[0][1]["contract"])
        # The two give-up outcomes must be distinguishable from the contract text alone: 'rework' keeps the
        # change and retries it after corrections, 'unresolvable' abandons it and reschedules from origin/main.
        self.assertIn("kept and retried after corrections", turns[0][1]["contract"])
        self.assertIn("abandoned", turns[0][1]["contract"])
        mc = m["impl"]["merge_conflict"]
        self.assertEqual(mc.get("outcome"), "rejected")
        self.assertEqual(mc["rejected_head"], "OURS0")                # a dropped key fails here
        self.assertEqual(mc["paths"], ["src/sofa/x.py"])             # the hunk names stay recorded
        resets = [a for a in log["git"] if "--hard" in a]
        self.assertTrue(any("THEIRS0" in a or "origin/main" in a for a in resets),
                        "worktree and branch must be reset to origin/main")
        self.assertEqual(m["impl"]["corrections"], 1)                # send_to_rework counted the round
        self.assertIn("unresolvable merge conflict", m["impl"]["last_correction"])
        self.assertEqual(pushed, [])                                 # the rejected head is not pushed
        self.assertFalse(any("push" in a for a in log["git"]))       # never touches main refs
        # The isolation promise covers the whole flow, not the last call: no other item is ever written.
        self.assertTrue(store.calls)
        self.assertTrue(all(c.get("item") == "sofa-1" for c in store.calls), store.calls)
        args = store.calls[-1]
        self.assertEqual(args["priority"], 0)                        # urgent rework
        self.assertIn("sofa:q-ready-for-implementation", args["add"])
        self.assertIn("sofa:next-implement", args["add"])

    def test_the_reject_record_is_persisted_before_the_worktree_reset(self):
        # c3 ordering: the durable reject record and the rework transition are written BEFORE the destructive
        # reset. A crash between them must leave a rescheduled task that still names the rejected head, never a
        # branch already discarded with no durable record of what was discarded.
        store, log = FakeStore(), {}
        p, t, m = self.conflicted(store, log)
        trace = []
        update = store.update

        def recording_update(*a, **kw):
            trace.append("store")
            return update(*a, **kw)

        store.update = recording_update
        fake = p.git

        def recording_git(tree, *a):
            if "--hard" in [str(x) for x in a]:
                trace.append("reset")
            return fake(tree, *a)

        p.git = recording_git

        def model_turn(task, step, context, **kw):
            return {"outcome": "unresolvable", "note": "cannot reconcile the hunks"}, "run-2"

        p.model_turn = model_turn
        p.finalize = lambda run, out: None
        p.run_checks = lambda tree: {"passed": True}
        p.merge_pull_request = lambda *a, **kw: True
        p.close_item = lambda *a, **kw: None
        self.assertEqual(p.validate(t), "implement")
        self.assertIn("store", trace)                                # the transition was persisted
        self.assertIn("reset", trace)                                # and the branch was reset
        self.assertLess(trace.index("store"), trace.index("reset"))  # write-ahead, not reset-first
        self.assertEqual(m["impl"]["merge_conflict"]["rejected_head"], "OURS0")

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
        self.assertEqual(p.validate(t), "adversarial-review")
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
        self.assertEqual(p.validate(t), "adversarial-review")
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
        self.assertEqual(p.validate(t), "adversarial-review")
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
        self.assertEqual(len(calls), 1)
        with patch.object(forge_module, "local_json", side_effect=record):
            w.abandon_pull_request({"id": "sofa-1"}, m)
        self.assertTrue(pr.get("abandoned"), "the retry closes the still-open pull request")
        # forge.close makes two local_json round-trips (state, then reason comment), so one close is not one
        # call: count only calls that target the pull request after the refused attempt.
        self.assertTrue(any("/pulls/9" in str(c[0]) for c in calls[1:]),
                        "the retry reached the forge again")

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
        # Promoter.review must pass test_inventory_revision beside test_inventory; a bare list hides that the
        # 221-entry inventory came from an earlier collection.
        ctx = self.review_context({"test_inventory": ["tests/sofa/test_promote.py"],
                                   "test_inventory_revision": "REV42"})
        self.assertEqual(ctx["test_inventory"], ["tests/sofa/test_promote.py"])
        # .get, not [..]: with the production line reverted the context lacks the key, and the guard must
        # fail as an assertion about the missing revision, not as an incidental KeyError.
        self.assertEqual(ctx.get("test_inventory_revision"), "REV42")

    def test_a_missing_inventory_revision_defaults_to_empty(self):
        ctx = self.review_context({"test_inventory": ["tests/sofa/test_promote.py"]})
        self.assertEqual(ctx.get("test_inventory_revision"), "")

    def test_an_explicit_null_inventory_revision_is_an_empty_string_not_none(self):
        # A record written with "test_inventory_revision": null must still hand the reviewer text to compare;
        # None would read as a revision that exists and merely disagrees with the inventory list.
        ctx = self.review_context({"test_inventory": ["tests/sofa/test_promote.py"],
                                   "test_inventory_revision": None})
        self.assertEqual(ctx.get("test_inventory_revision"), "")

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


if __name__ == "__main__":
    unittest.main()
