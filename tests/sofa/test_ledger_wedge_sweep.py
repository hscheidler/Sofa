"""Pre-implementation acceptance tests for the worker-less reservation sweep.

sofa-22533bdf0277f92df7664c76b794bae2 (protect-tests): every case here pins a done
promise, never today's output. C2 and C3 are red at base by design; they go green
on the candidate.

- test_dead_workerless_run_is_retired_and_the_pause_clears_with_no_operator_call
  guards C1: a real Ledger paused 'unreconciled provider request' with one reserved
  project-owned run holding one pending request and no live worker is retired and
  the pause clears inside one ledger_gate call, with no operator action.
- test_a_live_run_is_left_alone_whether_the_worker_map_keys_run_id_or_issue_id
  guards C2: a run whose worker is alive is left reserved with its request pending
  across repeated ledger_gate calls, whether the worker map keys run ids, issue ids
  or the pin's family. Red at base: base checks only run['item'] in self.workers.
- test_a_malformed_pin_member_does_not_crash_or_wedge_the_sweep guards review finding
  unhashable-pin-member: a non-string pin item/family never reaches a membership test
  unguarded, and the sweep retires the run instead of raising out of ledger_gate.
- test_an_unowned_or_foreign_actor_reservation_is_left_for_the_operator_and_named
  guards C3: a pin without claim_actor (or with a foreign one) stays reserved, the
  pause stays, and the refusal is named in the controller log. Red at base: base
  swallows the Refused silently.
- test_the_reconciled_path_still_clears_once_with_no_duplicate_recovery_event
  guards C4: the plain reconciled pause still clears exactly once with no sweep
  retirement and no duplicate ledger.recovered event.
- test_the_claim_release_hands_an_owned_item_back and
  test_the_claim_release_leaves_foreign_and_released_items_untouched guard C9's
  claim half: the sweep's release_orphaned_claim hands an ACTOR-owned
  in_progress item back to open/unassigned with the orphan note, and leaves a
  foreign or already-released item untouched. Red at base (release absent).
- test_the_claim_release_success_branch_runs_on_a_real_store executes that same
  success branch directly, with no sweep in the way, so a mutation skipping
  store.update, dropping the assignee/status guard or omitting the orphan note
  fails a case of its own.
- test_a_failed_claim_release_is_named guards the review finding
  orphaned-claim-release-failure-silent: a store failure is named via
  issue.release_blocked, never swallowed silently.
- test_the_claim_release_guards_the_notes_baseline guards the review finding
  orphan-claim-release-notes-lost-update: the guarded update carries the
  captured notes baseline, so a concurrent note is never clobbered.

Wrong changes these cases must catch are recorded in the protect-tests guards and
must be re-proved (mutation applied -> case fails -> reverted) at implement.
"""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from diwan import Ledger, PROJECT_ACTOR, Refused

from sofa import controller
from sofa.controller import Controller
from sofa.storage import Store


FREE_ROUTE = {"provider": "strata", "model": "local-fixture", "version": "fixture", "options": {},
              "input_usd_per_token": 0, "output_usd_per_token": 0, "max_output_tokens": 100}


def flat_pin(item, actor=PROJECT_ACTOR, family="fixture-family"):
    return {"item": item, "family": family, "step": "deliver", "process": "fixture",
            "claim_actor": actor, "routes": [FREE_ROUTE], "reserve_usd": 0, "tokens": 1000,
            "iterations": 3}


class WedgeSweepTests(unittest.TestCase):
    def setUp(self):
        self.fresh_ledger()

    def fresh_ledger(self):
        # One pool and one item space per case: the pause and the item's active run live in the ledger, so a
        # case that must LEAVE the pause standing cannot hand its pool to the next case.
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "ledger.sqlite"
        self.ledger = Ledger.create(self.path, 1, 2)
        self.addCleanup(self.ledger.close)

    def reserve_with_pending(self, item, actor=PROJECT_ACTOR):
        run = self.ledger.admit([flat_pin(item, actor=actor)])
        request = self.ledger.begin_request(run, FREE_ROUTE, 4, 4)
        self.ledger.pause("unreconciled provider request")
        return run, request

    def controller(self, workers=None):
        c = Controller(self.path.parent, {}, {"deliver": {"queue": "fixture"}})
        c.workers = workers or {}
        return c

    def gate(self, c, workers=None):
        events = []
        with (patch.object(controller, "ledger_path", return_value=self.path),
              patch.object(controller, "activity",
                           lambda event, **fields: events.append((event, fields)))):
            allowed = c.ledger_gate()
        return allowed, events

    def test_dead_workerless_run_is_retired_and_the_pause_clears_with_no_operator_call(self):
        # C1: worker-less reserved run with a pending request is retired and the pause
        # clears with no operator call, within one ledger_gate invocation.
        run, _request = self.reserve_with_pending("wedged-item")
        # The sweep's release seam reads the real store after retiring: the item must
        # exist, or a missing-issue failure aborts the sweep this C1 pin measures.
        Store(self.path.parent).create(id="wedged-item", title="wedged item", issue_type="task")
        c = self.controller()
        allowed, events = self.gate(c)
        self.assertTrue(allowed)
        self.assertIsNone(self.ledger.paused_reason())
        row = self.ledger.get(run)
        self.assertEqual(row["state"], "failed")
        self.assertEqual(self.ledger.usage(run)[0]["state"], "interrupted")
        self.assertIn("ledger.recovered", [event for event, _fields in events])
        self.assertIn("step.reservation_reconciled", [event for event, _fields in events])

    def test_the_retirement_event_keeps_its_pinned_name_and_fields(self):
        # Guards review finding sweep-retirement-event-unpinned: the sweep emits
        # step.reservation_reconciled with the issue and run, never a renamed event,
        # so log and alarm consumers keep reading the name the base path emits.
        run, _request = self.reserve_with_pending("event-item")
        Store(self.path.parent).create(id="event-item", title="event item", issue_type="task")
        c = self.controller()
        _allowed, events = self.gate(c)
        retired = [fields for event, fields in events if event == "step.reservation_reconciled"]
        self.assertEqual(len(retired), 1)
        self.assertEqual(retired[0]["issue"], "event-item")
        self.assertEqual(retired[0]["run"], run)
        self.assertNotIn("step.reservation_retired", [event for event, _fields in events])

    def test_the_release_failure_names_the_issue_directly(self):
        # Guards review finding orphaned-claim-release-failure-silent and the failed
        # guard proof: the helper's except branch itself names the issue, not only a
        # sweep. Deleting the issue.release_blocked call fails this case directly.
        class RefusingStore:
            def issue(self, item):
                raise KeyError("no such issue: unreadable-item")

        c = self.controller()
        events = []
        with patch.object(controller, "_store", lambda repo: RefusingStore()), \
                patch.object(controller, "activity",
                             lambda event, **fields: events.append((event, fields))):
            self.assertFalse(c.release_orphaned_claim("unreadable-item"))
        blocked = [fields for event, fields in events if event == "issue.release_blocked"]
        self.assertEqual(len(blocked), 1)
        self.assertEqual(blocked[0]["issue"], "unreadable-item")
        self.assertEqual(blocked[0]["error_class"], "KeyError")

    def test_the_claim_release_hands_an_owned_item_back(self):
        _run, _request = self.reserve_with_pending("owned-item")
        store = Store(self.path.parent)
        store.create(id="owned-item", title="owned item", issue_type="task")
        store.update("owned-item", set={"assignee": PROJECT_ACTOR, "status": "in_progress", "notes": "prior note"})
        c = self.controller()
        _allowed, events = self.gate(c)
        row = store.issue("owned-item")
        self.assertEqual((row["status"], row["assignee"]), ("open", None))
        self.assertIn("prior note", row["notes"])
        self.assertIn("Orphaned controller step", row["notes"])
        self.assertIn("issue.released", [event for event, _fields in events])

    def test_the_claim_release_success_branch_runs_on_a_real_store(self):
        # C9 claim half, executed directly instead of through the sweep: the
        # helper's own success branch is the surface the review asked to prove.
        # A mutation that skips store.update, drops the assignee/status guard or
        # omits the orphan note fails this case on a real Store record.
        store = Store(self.path.parent)
        store.create(id="direct-item", title="direct item", issue_type="task")
        store.update("direct-item", set={"assignee": PROJECT_ACTOR, "status": "in_progress",
                                         "notes": "prior note"})
        c = self.controller()
        events = []
        with patch.object(controller, "activity",
                          lambda event, **fields: events.append((event, fields))):
            c.release_orphaned_claim("direct-item")
        row = store.issue("direct-item")
        self.assertEqual((row["status"], row["assignee"]), ("open", None))
        self.assertIn("prior note", row["notes"])
        self.assertIn("Orphaned controller step", row["notes"])
        released = [fields for event, fields in events if event == "issue.released"]
        self.assertEqual([fields["issue"] for fields in released], ["direct-item"])

    def test_the_claim_release_leaves_foreign_and_released_items_untouched(self):
        for assignee, status, item in (("other-actor", "in_progress", "foreign-item"),
                                       (None, "open", "released-item")):
            with self.subTest(assignee=assignee, status=status):
                self.fresh_ledger()
                self.reserve_with_pending(item)
                store = Store(self.path.parent)
                store.create(id=item, title=item, issue_type="task")
                store.update(item, set={"assignee": assignee, "status": status, "notes": "keep"})
                c = self.controller()
                _allowed, events = self.gate(c)
                row = store.issue(item)
                self.assertEqual((row["status"], row["assignee"], row["notes"]), (status, assignee, "keep"))
                self.assertNotIn("issue.released", [event for event, _fields in events])

    def test_a_failed_claim_release_is_named(self):
        # The store seam refuses the claim read; the controller must name the issue via
        # issue.release_blocked, never swallow the failure. KeyError is the missing-issue
        # signal the release seam catches.
        self.reserve_with_pending("unreadable-item")
        c = self.controller()

        class RefusingStore:
            def issue(self, item):
                raise KeyError("no such issue: unreadable-item")

        with patch.object(controller, "_store", lambda repo: RefusingStore()):
            _allowed, events = self.gate(c)
        blocked = [fields for event, fields in events if event == "issue.release_blocked"]
        self.assertTrue(any(fields.get("issue") == "unreadable-item" for fields in blocked))
        self.assertTrue(any("unreadable-item" in str(fields.get("reason")) for fields in blocked))

    def test_the_claim_release_guards_the_notes_baseline(self):
        class RacingStore:
            def __init__(self):
                self.calls = None

            def issue(self, item):
                return {"status": "in_progress", "assignee": PROJECT_ACTOR, "notes": "old note"}

            def update(self, item, *, guard, set):
                self.calls = (item, guard, set)
                # A stale compare-and-set is refused with the refusal class the ledger names Refused, which
                # controller.ERRORS carries; model that instead of a KeyError outside the refusal vocabulary.
                raise Refused("notes changed by a concurrent writer")

        fake = RacingStore()
        c = self.controller()
        with patch.object(controller, "_store", lambda repo: fake), \
                patch.object(controller, "activity") as log:
            self.assertFalse(c.release_orphaned_claim("racy-item"))
        self.assertEqual(fake.calls[1]["notes"], "old note")
        self.assertEqual(log.call_args.args[0], "issue.release_blocked")

    def test_a_live_run_is_left_alone_whether_the_worker_map_keys_run_id_or_issue_id(self):
        # C2: a live run is untouched whether the worker map keys run ids, issue ids, or the pin's family
        # name. Red at base: base only checks run['item'] in self.workers. The family map is its own subTest
        # (review finding family-keyed-liveness-unpinned): dropping the family half of the liveness check
        # retires this live run, so this case fails.
        run, _request = self.reserve_with_pending("live-item")
        for label, workers in (("run-id", {run: object()}), ("issue-id", {"live-item": object()}),
                               ("family", {"fixture-family": object()})):
            with self.subTest(keys=label):
                self.ledger.pause("unreconciled provider request")
                c = self.controller(workers=workers)
                allowed, _events = self.gate(c)
                self.assertFalse(allowed)
                self.assertEqual(self.ledger.paused_reason(), "unreconciled provider request")
                self.assertEqual(self.ledger.get(run)["state"], "reserved")
                self.assertEqual(self.ledger.usage(run)[0]["state"], "pending")
                allowed, _events = self.gate(c)
                allowed, _events = self.gate(c)
                self.assertEqual(self.ledger.get(run)["state"], "reserved")
                self.assertEqual(self.ledger.usage(run)[0]["state"], "pending")

    def test_a_malformed_pin_member_does_not_crash_or_wedge_the_sweep(self):
        # Review finding unhashable-pin-member: a stored pin whose item/family is not a string must not reach
        # a membership test as-is. The sweep skips the malformed member, retires the worker-less run and
        # clears the pause, so ledger_gate raises no TypeError and the factory is not wedged by the shape.
        # Mutating the isinstance guards to a bare `x in self.workers` makes this case raise TypeError.
        run, _request = self.reserve_with_pending("shape-item")
        Store(self.path.parent).create(id="shape-item", title="shape item", issue_type="task")
        with self.ledger.transaction() as db:
            stored = json.loads(db.execute("SELECT pin FROM runs WHERE id=?", (run,)).fetchone()[0])
            stored["item"], stored["family"] = ["not-a-string"], {"family": "not-a-string"}
            db.execute("UPDATE runs SET pin=? WHERE id=?", (json.dumps(stored), run))
        c = self.controller()
        allowed, events = self.gate(c)
        self.assertTrue(allowed)
        self.assertIsNone(self.ledger.paused_reason())
        self.assertEqual(self.ledger.get(run)["state"], "failed")
        self.assertIn("step.reservation_reconciled", [event for event, _fields in events])

    def test_an_unowned_or_foreign_actor_reservation_is_left_for_the_operator_and_named(self):
        # C3: ownership-scoped retirement; a refused run is named, not swallowed. Red at
        # base: base catches Refused and continues without logging per run.
        for actor in (None, "some-other-actor"):
            with self.subTest(actor=actor):
                # A refused retirement keeps the pause and keeps the item's run reserved, so a shared pool would
                # refuse the second admit() with exactly the pause this case must leave standing.
                self.fresh_ledger()
                run, _request = self.reserve_with_pending("foreign-item", actor=actor)
                c = self.controller()
                allowed, events = self.gate(c)
                self.assertFalse(allowed)
                self.assertEqual(self.ledger.paused_reason(), "unreconciled provider request")
                self.assertEqual(self.ledger.get(run)["state"], "reserved")
                self.assertEqual(self.ledger.usage(run)[0]["state"], "pending")
                blocked = [fields for event, fields in events if event == "ledger.blocked"]
                self.assertTrue(any(run in json.dumps(fields, default=str) for fields in blocked),
                                "the refused run must be named in the controller log")

    def test_the_reconciled_path_still_clears_once_with_no_duplicate_recovery_event(self):
        # C4: the plain reconciled pause clears exactly once; the sweep neither retires
        # a run with no pending request nor emits a duplicate ledger.recovered event.
        run = self.ledger.admit([flat_pin("quiet-item")])
        self.ledger.pause("unreconciled provider request")
        c = self.controller()
        allowed, events = self.gate(c)
        self.assertTrue(allowed)
        self.assertIsNone(self.ledger.paused_reason())
        recovered = [event for event, _fields in events if event == "ledger.recovered"]
        self.assertEqual(len(recovered), 1)
        self.assertEqual(self.ledger.get(run)["state"], "reserved")
        self.assertNotIn("step.reservation_retired", [event for event, _fields in events])
        self.assertNotIn("step.reservation_reconciled", [event for event, _fields in events])

    def test_the_dead_delivery_reproduction_scenario_clears_within_ten_ticks_with_no_operator_call(self):
        # C10 sensor (sofa-22533bdf0277f92df7664c76b794bae2): the named reproduction module
        # tests.sofa.test_ledger_wedge_repro.DeadDeliveryLedgerWedgeRepro is absent at base and its
        # origin branch ref is absent (operator decision sofa-a6op3rhrvr2fi2nu), so its scenario is
        # replayed in-process: a dead delivery run left reserved with one pending request, driven by
        # the repeated ledger_gate calls an advance() tick loop produces, must clear within ten ticks
        # with no operator action. Carries C10; C1's single-call pin above stays separate.
        run, _request = self.reserve_with_pending("repro-item")
        # The item must exist for the sweep's release seam; see the C1 pin.
        Store(self.path.parent).create(id="repro-item", title="repro item", issue_type="task")
        c = self.controller()
        allowed = False
        events = []
        for _tick in range(10):
            allowed, events = self.gate(c)
            if allowed:
                break
        self.assertTrue(allowed, "the reproduction scenario must clear within ten ticks")
        self.assertIsNone(self.ledger.paused_reason())
        self.assertEqual(self.ledger.get(run)["state"], "failed")
        self.assertEqual(self.ledger.usage(run)[0]["state"], "interrupted")
        self.assertIn("ledger.recovered", [event for event, _fields in events])

    def test_after_the_sweep_the_item_is_reclaimable_with_no_chufu_slot_occupied(self):
        # C9 ledger half: the freed slot lets the same item be admitted again.
        run, _request = self.reserve_with_pending("reclaim-item")
        # The item must exist for the sweep's release seam; see the C1 pin.
        Store(self.path.parent).create(id="reclaim-item", title="reclaim item", issue_type="task")
        c = self.controller()
        self.gate(c)
        self.assertEqual(self.ledger.get(run)["state"], "failed")
        again = self.ledger.admit([flat_pin("reclaim-item")])
        self.assertNotEqual(again, run)


if __name__ == "__main__":
    unittest.main()
