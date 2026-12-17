"""The operator answer path: a native manual gate is a prerequisite of its waiter.

The pre-existing ``decide`` and ``recovery`` contracts, and the store's ready query, all read an item's own
``blocks`` edges as its prerequisites, so ``manual_gate`` must link the waiter to the gate. When the ottoman
rewire pointed the link the other way, nothing could answer a gate: ``decide`` refused "missing native manual
gate" and every human gate stalled forever. These tests pin the wiring and the answer path.
"""
import io
import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

from diwan import Refused
from sofa.decisions import decide, open_decision, tick
from sofa.planning import persist
from sofa.project import reconcile_prs
from sofa.storage import Store


class ManualGateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        (self.repo / ".sofa").mkdir()
        self.store = Store(self.repo)

    def tearDown(self):
        self.tmp.cleanup()

    def waiter(self, **extra):
        return self.store.create(title="waiter", description="w", issue_type="chore",
                                 metadata={"sofa": {}}, **extra)

    def test_manual_gate_is_a_prerequisite_of_its_waiter(self):
        w = self.waiter()
        gate = self.store.manual_gate(w["id"], "Approve?")
        # The waiter owns the blocks link; the gate carries no link back, yet gates_for still finds it.
        self.assertIn({"target": gate["id"], "type": "blocks"}, self.store.links(w["id"]))
        self.assertEqual(self.store.links(gate["id"]), [])
        self.assertEqual([g["id"] for g in self.store.gates_for(w["id"])], [gate["id"]])

    def test_open_gate_blocks_readiness_until_it_closes(self):
        w = self.waiter(labels=["sofa:q-ready-for-implementation"])
        gate = self.store.manual_gate(w["id"], "Approve?")
        self.assertEqual([r["id"] for r in self.store.ready(labels=["sofa:q-ready-for-implementation"])], [])
        self.store.resolve_gate(gate["id"], "approved")
        self.assertEqual([r["id"] for r in self.store.ready(labels=["sofa:q-ready-for-implementation"])],
                         [w["id"]])

    def test_decide_answers_a_manual_gate_and_resumes_the_waiter(self):
        w = self.waiter(labels=["sofa:step-pending"])
        item = self.store.issue(w["id"])
        open_decision(self.store, item, "run-1", "Approve?",
                      {"owner": "operator", "gate_seconds": 3600}, "ready-for-implementation", "worktree")
        item["metadata"]["sofa"]["next_step"] = "human-gate"
        persist(self.store, item, add=["sofa:waiting"])
        gate_id = self.store.issue(w["id"])["metadata"]["sofa"]["decision"]["id"]

        out = decide(self.store, w["id"], gate_id, "approved", "operator", "go")

        self.assertEqual(out["state"], "approved")
        after = self.store.issue(w["id"])
        self.assertEqual(after["metadata"]["sofa"]["next_step"], "worktree")
        self.assertIn("sofa:q-ready-for-implementation", after["labels"])
        self.assertNotIn("sofa:waiting", after["labels"])
        self.assertEqual(self.store.issue(gate_id)["status"], "closed")

    def test_decide_refuses_a_gate_that_is_not_wired_to_the_waiter(self):
        w = self.waiter(labels=["sofa:step-pending"])
        item = self.store.issue(w["id"])
        open_decision(self.store, item, "run-1", "Approve?",
                      {"owner": "operator", "gate_seconds": 3600}, "ready-for-implementation", "worktree")
        item["metadata"]["sofa"]["next_step"] = "human-gate"
        persist(self.store, item, add=["sofa:waiting"])
        gate_id = self.store.issue(w["id"])["metadata"]["sofa"]["decision"]["id"]
        # Break the prerequisite edge: a gate the waiter no longer waits on cannot be answered.
        self.store.unlink(w["id"], gate_id, "blocks")
        with self.assertRaises(Refused) as caught:
            decide(self.store, w["id"], gate_id, "approved", "operator", "go")
        self.assertIn("native manual gate", str(caught.exception))

    def test_a_reopened_gate_does_not_inherit_the_previous_answer(self):
        # A second gate on the same item must not read as already answered. metadata JSON-merges recursively
        # (RFC 7386), so a fresh decision record that omits `answer` would keep the earlier gate's answer and
        # `at`; a waiting escalation gate then looked answered (observed on a review escalation that carried a
        # prior high-risk approval's answer).
        w = self.waiter(labels=["sofa:step-pending"])
        item = self.store.issue(w["id"])
        open_decision(self.store, item, "run-1", "Approve high risk?",
                      {"owner": "operator", "gate_seconds": 3600}, "ready-for-implementation", "worktree")
        item["metadata"]["sofa"]["next_step"] = "human-gate"
        persist(self.store, item, add=["sofa:waiting"])
        first = self.store.issue(w["id"])["metadata"]["sofa"]["decision"]["id"]
        decide(self.store, w["id"], first, "approved", "operator", "go")

        reopened = self.store.issue(w["id"])
        reopened["metadata"]["sofa"]["next_step"] = "human-gate"
        open_decision(self.store, reopened, "run-2", "Review: keep reworking or merge?",
                      {"owner": "operator", "gate_seconds": 3600}, "pull-request", "merge")
        persist(self.store, reopened, add=["sofa:waiting"])

        d = self.store.issue(w["id"])["metadata"]["sofa"]["decision"]
        self.assertEqual(d["state"], "waiting")
        self.assertEqual(d["question"], "Review: keep reworking or merge?")
        self.assertNotIn("answer", d)
        self.assertNotIn("actor", d)
        self.assertNotIn("at", d)

    def test_decide_accepts_an_identical_replay_and_stays_unchanged(self):
        # decide is re-entered in normal use: tick replays a decision whose outcome a
        # crash already recorded (decisions.py:118), and an operator repeating the same
        # answer must not append a second history entry or move the recorded instant.
        w = self.waiter(labels=["sofa:step-pending"])
        item = self.store.issue(w["id"])
        open_decision(self.store, item, "run-1", "Approve?",
                      {"owner": "operator", "gate_seconds": 3600}, "ready-for-implementation", "worktree")
        item["metadata"]["sofa"]["next_step"] = "human-gate"
        persist(self.store, item, add=["sofa:waiting"])
        gate_id = self.store.issue(w["id"])["metadata"]["sofa"]["decision"]["id"]

        first = decide(self.store, w["id"], gate_id, "approved", "operator", "go")
        labels = list(self.store.issue(w["id"])["labels"])
        second = decide(self.store, w["id"], gate_id, "approved", "operator", "go")

        self.assertEqual(second, first)
        self.assertEqual(second["state"], "approved")
        self.assertEqual(second["actor"], "operator")
        self.assertEqual(second["answer"], "go")
        self.assertEqual(second["at"], first["at"])
        after = self.store.issue(w["id"])
        self.assertEqual(len(after["metadata"]["sofa"]["decisions"]), 1)
        self.assertEqual(after["metadata"]["sofa"]["decisions"][0]["at"], first["at"])
        self.assertEqual(sorted(after["labels"]), sorted(labels))
        self.assertEqual(self.store.issue(gate_id)["status"], "closed")

    def test_decide_refuses_a_conflicting_replay(self):
        # A second, different answer to the same gate is a caller error, not a rewrite:
        # the recorded outcome must survive so tick and recovery can replay it.
        w = self.waiter(labels=["sofa:step-pending"])
        item = self.store.issue(w["id"])
        open_decision(self.store, item, "run-1", "Approve?",
                      {"owner": "operator", "gate_seconds": 3600}, "ready-for-implementation", "worktree")
        item["metadata"]["sofa"]["next_step"] = "human-gate"
        persist(self.store, item, add=["sofa:waiting"])
        gate_id = self.store.issue(w["id"])["metadata"]["sofa"]["decision"]["id"]

        first = decide(self.store, w["id"], gate_id, "approved", "operator", "go")
        with self.assertRaises(Refused) as caught:
            decide(self.store, w["id"], gate_id, "approved", "operator", "no")
        self.assertIn("conflicting decision replay", str(caught.exception))
        after = self.store.issue(w["id"])
        self.assertEqual(after["metadata"]["sofa"]["decision"]["answer"], first["answer"])
        self.assertEqual(len(after["metadata"]["sofa"]["decisions"]), 1)
        self.assertEqual(self.store.issue(gate_id)["status"], "closed")


    def parked_waiter(self, pr=None):
        """Open one merge-approval gate on a fresh waiter parked at the merge."""
        w = self.waiter(labels=["sofa:step-pending"])
        item = self.store.issue(w["id"])
        open_decision(self.store, item, "run-1", "Approve the merge?",
                      {"owner": "operator", "gate_seconds": 3600}, "pull-request", "merge")
        item["metadata"]["sofa"]["next_step"] = "human-gate"
        if pr is not None:
            item["metadata"]["sofa"]["pr"] = pr
        persist(self.store, item, add=["sofa:waiting"])
        return w["id"], self.store.issue(w["id"])["metadata"]["sofa"]["decision"]["id"]

    def test_park_sets_pr_reconcile_pending_and_makes_no_forge_call(self):
        # c8: a deny or an expiry parks the waiter with pr_reconcile=pending, so the
        # reconcile-prs sweep, not decide, comments and closes the pull request later.
        # decide has no op/repo handle and must not import promote to reach the forge;
        # promote imports decisions at module level, so that import would cycle.
        waiter, gate_id = self.parked_waiter()
        # Pop the cache so a hypothetical import inside decide is a fresh, detectable
        # import; the guarded restore keeps a failed run from leaking module state.
        saved = sys.modules.pop("sofa.promote", None)
        try:
            decide(self.store, waiter, gate_id, "denied", "operator", "not now")
            denied = self.store.issue(waiter)
            self.assertEqual(denied["metadata"]["sofa"]["next_step"], "parked")
            self.assertEqual(denied["metadata"]["sofa"]["pr_reconcile"], "pending")
            self.assertNotIn("sofa.promote", sys.modules)
        finally:
            if saved is not None:
                sys.modules["sofa.promote"] = saved
            else:
                sys.modules.pop("sofa.promote", None)

        waiter, gate_id = self.parked_waiter()
        d = self.store.issue(waiter)["metadata"]["sofa"]["decision"]
        late = datetime.fromisoformat(d["deadline"]) + timedelta(seconds=1)
        saved = sys.modules.pop("sofa.promote", None)
        try:
            out = tick(self.store, now=late)
            self.assertEqual([r["state"] for r in out], ["expired"])
            self.assertNotIn("sofa.promote", sys.modules)
        finally:
            if saved is not None:
                sys.modules["sofa.promote"] = saved
            else:
                sys.modules.pop("sofa.promote", None)
        expired = self.store.issue(waiter)
        self.assertEqual(expired["metadata"]["sofa"]["next_step"], "parked")
        self.assertEqual(expired["metadata"]["sofa"]["pr_reconcile"], "pending")

    def test_approved_gate_leaves_pr_reconcile_unset(self):
        # Complement to the park case: only the deny/expiry branch writes the marker,
        # so the sweep cannot mistake an approved merge for a parked one.
        waiter, gate_id = self.parked_waiter(pr=44)
        decide(self.store, waiter, gate_id, "approved", "operator", "merge it")
        self.assertNotIn("pr_reconcile", self.store.issue(waiter)["metadata"]["sofa"])

    def test_reconcile_prs_comments_closes_and_clears_pending(self):
        # The sweep is the consumer of the marker: it comments the park reason, closes
        # the pull request through the forge, then clears the pending marker.
        waiter, gate_id = self.parked_waiter(pr=42)
        decide(self.store, waiter, gate_id, "denied", "operator", "not now")

        class Forge:
            def __init__(self):
                self.calls = []

            def comment(self, number, body):
                self.calls.append(("comment", number, body))

            def close(self, number):
                self.calls.append(("close", number))

        forge = Forge()
        out = reconcile_prs(self.repo, {}, forge=forge)
        self.assertEqual([c[0] for c in forge.calls], ["comment", "close"])
        self.assertEqual([c[1] for c in forge.calls], [42, 42])
        self.assertIn("not now", forge.calls[0][2])
        self.assertEqual(out["swept"], [{"item": waiter, "pr": 42}])
        self.assertNotIn("pr_reconcile", self.store.issue(waiter)["metadata"]["sofa"])

    def test_resumed_and_reapproved_gate_is_not_swept(self):
        # A deny parks the waiter with pr_reconcile=pending; the operator then reopens the gate on the same
        # waiter and approves it. The resume branch clears the marker and the sweep acts only on a waiter
        # still parked, so the pull request the gate just approved is neither commented on nor closed.
        waiter, gate_id = self.parked_waiter(pr=42)
        decide(self.store, waiter, gate_id, "denied", "operator", "not now")
        self.assertEqual(self.store.issue(waiter)["metadata"]["sofa"]["pr_reconcile"], "pending")

        reopened = self.store.issue(waiter)
        reopened["metadata"]["sofa"]["next_step"] = "human-gate"
        open_decision(self.store, reopened, "run-2", "Approve the merge?",
                      {"owner": "operator", "gate_seconds": 3600}, "pull-request", "merge")
        persist(self.store, reopened, add=["sofa:waiting"])
        second = self.store.issue(waiter)["metadata"]["sofa"]["decision"]["id"]
        decide(self.store, waiter, second, "approved", "operator", "merge it")

        after = self.store.issue(waiter)["metadata"]["sofa"]
        self.assertEqual(after["next_step"], "merge")
        self.assertNotIn("pr_reconcile", after)
        self.assertNotIn("park_reason", after)

        class Forge:
            def __init__(self):
                self.calls = []

            def comment(self, number, body):
                self.calls.append(("comment", number, body))

            def close(self, number):
                self.calls.append(("close", number))

        forge = Forge()
        out = reconcile_prs(self.repo, {}, forge=forge)
        self.assertEqual(forge.calls, [])
        self.assertEqual(out, {"swept": [], "skipped": [], "failed": []})

    def test_reconcile_prs_keeps_the_marker_when_the_comment_fails(self):
        # A forge failure is recorded per item and the marker stays retryable, so the next run posts the park
        # reason rather than leaving the pull request open with nothing on it.
        waiter, gate_id = self.parked_waiter(pr=42)
        decide(self.store, waiter, gate_id, "denied", "operator", "not now")

        class Failing:
            def __init__(self):
                self.calls = []

            def comment(self, number, body):
                self.calls.append(("comment", number))
                raise OSError("gh is not on PATH")

            def close(self, number):
                self.calls.append(("close", number))

        forge = Failing()
        out = reconcile_prs(self.repo, {}, forge=forge)
        self.assertEqual(forge.calls, [("comment", 42)])
        self.assertEqual([f["stage"] for f in out["failed"]], ["comment"])
        self.assertEqual([f["pr"] for f in out["failed"]], [42])
        self.assertEqual(out["swept"], [])
        self.assertEqual(self.store.issue(waiter)["metadata"]["sofa"]["pr_reconcile"], "pending")

    def test_reconcile_prs_retries_a_commented_marker_without_reposting(self):
        # The crash window the 'commented' state exists for: the comment landed, the close did not. A retry
        # closes without posting the same park reason twice, and the failed entry names the stage.
        waiter, gate_id = self.parked_waiter(pr=42)
        decide(self.store, waiter, gate_id, "denied", "operator", "not now")

        class Half:
            def __init__(self):
                self.calls = []

            def comment(self, number, body):
                self.calls.append(("comment", number))

            def close(self, number):
                self.calls.append(("close", number))
                raise OSError("forge 5xx")

        half = Half()
        first = reconcile_prs(self.repo, {}, forge=half)
        self.assertEqual(half.calls, [("comment", 42), ("close", 42)])
        self.assertEqual([f["stage"] for f in first["failed"]], ["close"])
        self.assertEqual(self.store.issue(waiter)["metadata"]["sofa"]["pr_reconcile"], "commented")

        class Working:
            def __init__(self):
                self.calls = []

            def comment(self, number, body):
                self.calls.append(("comment", number))

            def close(self, number):
                self.calls.append(("close", number))

        working = Working()
        second = reconcile_prs(self.repo, {}, forge=working)
        self.assertEqual(working.calls, [("close", 42)])
        self.assertEqual(second["swept"], [{"item": waiter, "pr": 42}])
        self.assertNotIn("pr_reconcile", self.store.issue(waiter)["metadata"]["sofa"])

    def test_reconcile_prs_skips_unreadable_and_missing_pr_numbers(self):
        # Neither marker is left dangling and neither number reaches the forge: both clear to 'skipped' with
        # the reason that refused them.
        unreadable, gate_id = self.parked_waiter(pr="abc")
        decide(self.store, unreadable, gate_id, "denied", "operator", "not now")
        missing, gate_id = self.parked_waiter()
        decide(self.store, missing, gate_id, "denied", "operator", "not now")

        class Forge:
            def __init__(self):
                self.calls = []

            def comment(self, number, body):
                self.calls.append(("comment", number, body))

            def close(self, number):
                self.calls.append(("close", number))

        forge = Forge()
        out = reconcile_prs(self.repo, {}, forge=forge)
        self.assertEqual(forge.calls, [])
        self.assertEqual(sorted(r["item"] for r in out["skipped"]), sorted([unreadable, missing]))
        reasons = {r["item"]: r["reason"] for r in out["skipped"]}
        self.assertIn("unreadable", reasons[unreadable])
        self.assertIn("no pull-request number", reasons[missing])
        for item in (unreadable, missing):
            self.assertEqual(self.store.issue(item)["metadata"]["sofa"]["pr_reconcile"], "skipped")

    def test_reconcile_prs_cli_prints_the_report_and_exits_nonzero_on_failure(self):
        # The new action's caller-visible contract: the sweep report reaches stdout and a nonempty failed
        # list exits 1, so an operator script sees the failure. The Git root resolution is patched out
        # because this case pins the dispatch, not Git's own check.
        from sofa import project as project_module
        report = {"swept": [], "skipped": [],
                  "failed": [{"item": "x", "pr": 7, "stage": "close", "error": "down"}]}
        with mock.patch.object(project_module, "project_root", return_value=self.repo), \
                mock.patch.object(project_module, "reconcile_prs", return_value=report) as sweep, \
                mock.patch("sys.argv", ["sofa", "reconcile-prs", str(self.repo)]), \
                mock.patch("sys.stdout", new_callable=io.StringIO) as out:
            self.assertEqual(project_module.main(), 1)
        sweep.assert_called_once()
        self.assertEqual(json.loads(out.getvalue()), report)

    def test_reconcile_prs_rechecks_the_live_waiter_before_acting(self):
        # The batch listing is taken once, and one sweep spends a gh round-trip per item, so an operator's
        # decide can resume a later waiter while the sweep works through earlier ones. The snapshot below
        # still shows that waiter parked and pending; the live record was approved and resumed, so the sweep
        # must post nothing, close nothing and sweep nothing for it.
        waiter, gate_id = self.parked_waiter(pr=42)
        decide(self.store, waiter, gate_id, "denied", "operator", "not now")
        from sofa import planning
        stale = [r for r in planning.rows(self.store, "--all") if r["id"] == waiter]
        self.assertEqual([(i["id"], (i["metadata"] or {})["sofa"]["next_step"]) for i in stale],
                         [(waiter, "parked")])

        reopened = self.store.issue(waiter)
        reopened["metadata"]["sofa"]["next_step"] = "human-gate"
        open_decision(self.store, reopened, "run-2", "Approve the merge?",
                      {"owner": "operator", "gate_seconds": 3600}, "pull-request", "merge")
        persist(self.store, reopened, add=["sofa:waiting"])
        second = self.store.issue(waiter)["metadata"]["sofa"]["decision"]["id"]
        decide(self.store, waiter, second, "approved", "operator", "merge it")

        class Forge:
            def __init__(self):
                self.calls = []

            def comment(self, number, body):
                self.calls.append(("comment", number, body))

            def close(self, number):
                self.calls.append(("close", number))

        forge = Forge()
        with mock.patch.object(planning, "rows", return_value=stale) as listing:
            out = reconcile_prs(self.repo, {}, forge=forge)
        listing.assert_called_once()
        self.assertEqual(forge.calls, [])
        self.assertEqual(out, {"swept": [], "skipped": [], "failed": []})
        self.assertNotIn("pr_reconcile", self.store.issue(waiter)["metadata"]["sofa"])

    def test_reconcile_prs_sweeps_an_earlier_waiter_and_spares_a_later_resumed_one(self):
        # Two items in one batch: the listing below still shows both parked and pending, the operator
        # resumed the later waiter before the sweep ran, and the sweep must sweep the earlier pull
        # request while leaving the resumed one untouched. Only a per-item live re-read does that.
        first, gate_id = self.parked_waiter(pr=41)
        decide(self.store, first, gate_id, "denied", "operator", "not now")
        second, gate_id = self.parked_waiter(pr=42)
        decide(self.store, second, gate_id, "denied", "operator", "not now")
        from sofa import planning
        stale = [r for r in planning.rows(self.store, "--all") if r["id"] in (first, second)]
        self.assertEqual(sorted((r["id"], r["metadata"]["sofa"]["next_step"]) for r in stale),
                         sorted([(first, "parked"), (second, "parked")]))

        reopened = self.store.issue(second)
        reopened["metadata"]["sofa"]["next_step"] = "human-gate"
        open_decision(self.store, reopened, "run-2", "Approve the merge?",
                      {"owner": "operator", "gate_seconds": 3600}, "pull-request", "merge")
        persist(self.store, reopened, add=["sofa:waiting"])
        second_gate = self.store.issue(second)["metadata"]["sofa"]["decision"]["id"]
        decide(self.store, second, second_gate, "approved", "operator", "merge it")

        class Forge:
            def __init__(self):
                self.calls = []

            def comment(self, number, body):
                self.calls.append(("comment", number, body))

            def close(self, number):
                self.calls.append(("close", number))

        forge = Forge()
        with mock.patch.object(planning, "rows", return_value=stale):
            out = reconcile_prs(self.repo, {}, forge=forge)
        self.assertEqual([c[:2] for c in forge.calls], [("comment", 41), ("close", 41)])
        self.assertEqual(out["swept"], [{"item": first, "pr": 41}])
        self.assertEqual(out["failed"], [])
        after = self.store.issue(second)["metadata"]["sofa"]
        self.assertEqual(after["next_step"], "merge")
        self.assertNotIn("pr_reconcile", after)


if __name__ == "__main__":
    unittest.main()
