import copy
import tempfile
import unittest
from pathlib import Path

from sofa.baseline import CRC_BLOB, CRC_CASE, CRC_PATH, CRC_REASON, allowed_crc_skip
from sofa.candidate_checks import COMMANDS, checks_pass
from unittest import mock

from sofa.delivery import DELIVERY_CONTRACTS, Delivery, check_verification, review_result
from diwan import CorrectionLimit, Refused


class CandidateEvidence(unittest.TestCase):
    def test_reject_incomplete_mismatched_or_filtered_merge(self):
        head = "a" * 40
        rows = [dict(name=n, command=c, revision=head, exit=0, diagnostics=[]) for n, c, _ in COMMANDS]
        rows[1]["application_linked"] = True
        rows[2].update(inventory_exit=0, selection="unfiltered", inventory=12, counts={"total": 12, "passed": 12})
        clean = dict(phase="merge", revision=head, checks=rows)
        self.assertTrue(checks_pass(clean, head, "merge"))
        for i, change in ((2, {"selection": "filtered"}), (2, {"exit": 124}), (1, {"application_linked": False}),
                          (0, {"revision": "b"*40}), (2, {"counts": {"passed": 11, "total": 11}}),
                          (2, {"counts": None}), (2, {"diagnostics": ["ASAN_output.33"]})):
            with self.subTest(change=change):
                record = copy.deepcopy(clean)
                record["checks"][i].update(change)
                self.assertFalse(checks_pass(record, head, "merge"))
        self.assertFalse(checks_pass({**clean, "checks": rows[1:]}, head, "merge"))
        self.assertFalse(checks_pass(clean, head, "check-build"))

    def test_skip_requires_exact_source_case_reason_and_inventory(self):
        tree = "/private/fixture"
        path = tree + "/" + CRC_PATH
        xml = (f"<MatchingTests><TestCase><Name>{CRC_CASE}</Name><SourceInfo><File>{path}</File>"
               f"<Line>233</Line></SourceInfo></TestCase><TestCase><Name>other</Name></TestCase></MatchingTests>")
        counts = {"total": 2, "passed": 1, "skipped": 1}
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp)/"unit.log"
            log.write_text(f"{path}:234: skipped: '{CRC_REASON}'\n0.000 s: {CRC_CASE}\n")
            self.assertTrue(allowed_crc_skip(log, xml, tree, CRC_BLOB, counts))
            for inventory, blob, totals in ((xml.replace(CRC_CASE, "different case"), CRC_BLOB, counts),
                                           (xml, "changed", counts), (xml, CRC_BLOB, {**counts, "failed": 1})):
                self.assertFalse(allowed_crc_skip(log, inventory, tree, blob, totals))
            log.write_text(log.read_text().replace(CRC_REASON, "unexpected reason"))
            self.assertFalse(allowed_crc_skip(log, xml, tree, CRC_BLOB, counts))

    def test_failed_criterion_or_prediction_cannot_stand_in_for_review(self):
        verdict = {"integrity": "sensors-intact", "criteria": [dict(id="a", verdict="fail", evidence="expected 1")]}
        self.assertFalse(check_verification(verdict, {"a"}))
        with self.assertRaises(Refused):
            check_verification(verdict, {"a", "b"})
        with self.assertRaises(Refused):
            review_result({}, ["review-behavior"])
        with self.assertRaises((Refused, KeyError)):
            review_result({"review-behavior": {"probability": 1.0}}, ["review-behavior"])

    def test_missing_verification_fields_are_a_clean_refusal(self):
        # A reply that dropped a load-bearing field (criteria or integrity) is a clear refusal, never a KeyError.
        for bad in ({"integrity": "sensors-intact"}, {"criteria": []}, {}):
            with self.subTest(bad=bad), self.assertRaises(Refused):
                check_verification(bad, {"a"})


class RecordingStore:
    def __init__(self):
        self.updates = []

    def update(self, *args, **kwargs):
        self.updates.append((args, kwargs))


class CountingLedger:
    """The ledger's correction accounting: a round past the cap raises CorrectionLimit, as its contract says."""

    def __init__(self, cap):
        self.cap = cap
        self.calls = []

    def correction(self, item, round_, cap):
        self.calls.append((item, round_, cap))
        if int(round_) > cap:
            raise CorrectionLimit()


class OrderingLedger:
    """A ledger that cannot order the string round label against the integer cap, so every call raises
    TypeError; this drives Delivery.correct's own cap fallback, the second arm of its ledger consult."""

    def __init__(self):
        self.calls = []

    def correction(self, item, round_, cap):
        self.calls.append((item, round_, cap))
        if round_ > cap:  # str vs int: always TypeError, never CorrectionLimit
            raise CorrectionLimit()


class PermissiveLedger:
    """A ledger whose own round accounting accepts a round delivery counts as past the cap (its counters are
    behind after a recovery), so the consult returns normally and delivery's local comparison decides; the
    durable entry must then name delivery as the decider, not the ledger that allowed."""

    def __init__(self):
        self.calls = []

    def correction(self, item, round_, cap):
        self.calls.append((item, round_, cap))


class CorrectionBranches(unittest.TestCase):
    """c5 regression guard: the accepted non-urgent correction branch of Delivery.correct.

    Pins delivery.py:359-367 (round, route, history, plain persist) and the accepted
    path of diwan's Ledger.correction, which stores one round label in the ledger
    corrections table (diwan/__init__.py:444-451).
    """

    def _delivery(self, tmp):
        instance = Delivery.__new__(Delivery)
        instance.state = Path(tmp)
        instance.actor = "sofa-delivery"
        instance.store = RecordingStore()
        instance.ledger = CountingLedger(2)
        return instance

    @staticmethod
    def _task(cap, round_):
        return {"id": "sofa-test-loop", "metadata": {"sofa": {
            "delivery": {"round": round_, "cap": cap, "head": "a" * 40, "history": []}}}}

    def test_continue(self):
        import sqlite3

        from diwan import Ledger

        with tempfile.TemporaryDirectory() as tmp:
            delivery = self._delivery(tmp)
            database = Path(tmp) / "ledger.db"
            delivery.ledger = Ledger.create(database, 100, 200)
            task = self._task(2, 0)
            with mock.patch("sofa.delivery.persist") as persist:
                with mock.patch("sofa.delivery.cursor_labels", return_value=set()):
                    Delivery.correct(delivery, task, "implement", "wrong")
            raw = sqlite3.connect(str(database))
            try:
                rows = raw.execute("SELECT item, round_id, cap FROM corrections").fetchall()
            finally:
                raw.close()
        m = task["metadata"]["sofa"]
        self.assertEqual(m["next_step"], "implement")
        self.assertEqual(m["delivery"]["round"], 1)
        self.assertEqual(m["delivery"]["route"], "implementation")
        self.assertEqual(len(m["delivery"]["history"]), 1)
        self.assertEqual(persist.call_count, 1)
        self.assertEqual(persist.call_args.kwargs.get("add"), None)
        self.assertEqual(m["delivery"]["history"][-1]["cap_source"], "ledger")
        self.assertEqual(rows, [("sofa-test-loop", "1", 2)])

    def test_accepted_correction_updates_task_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            delivery = self._delivery(tmp)
            task = self._task(2, 0)
            with mock.patch("sofa.delivery.persist") as persist:
                with mock.patch("sofa.delivery.cursor_labels", return_value=set()):
                    Delivery.correct(delivery, task, "implement", "wrong")
        m = task["metadata"]["sofa"]
        self.assertEqual(m["delivery"]["route"], "implementation")
        self.assertEqual(m["delivery"]["round"], 1)
        self.assertNotIn("park_reason", m)
        self.assertEqual(persist.call_count, 1)
        self.assertEqual(persist.call_args.kwargs.get("add"), None)
        self.assertEqual(len(m["delivery"]["history"]), 1)
        self.assertEqual(m["next_step"], "implement")
        self.assertEqual(delivery.ledger.calls[-1], ("sofa-test-loop", "1", 2))

    def test_correction_rejects_non_integer_cap(self):
        """diwan's Ledger.correction refuses a cap that is not a non-negative int (diwan/__init__.py:444-451)."""
        from diwan import Ledger

        with tempfile.TemporaryDirectory() as tmp:
            ledger = Ledger.create(Path(tmp) / "ledger.db", 100, 200)
            for bad in ("2", None, 2.0, -1):
                with self.subTest(bad=bad), self.assertRaises(ValueError):
                    ledger.correction("sofa-test-loop", "1", bad)
            ledger.correction("sofa-test-loop", "1", 2)

    def test_accepted_correction_records_durable_history_and_receipt(self):
        """The accepted branch keeps the round and its retained evidence on disk (delivery.py:359-367)."""
        import json

        with tempfile.TemporaryDirectory() as tmp:
            delivery = self._delivery(tmp)
            task = self._task(2, 0)
            task["metadata"]["sofa"]["delivery"]["verification"] = {"integrity": "sensors-intact"}
            with mock.patch("sofa.delivery.persist"):
                with mock.patch("sofa.delivery.cursor_labels", return_value=set()):
                    Delivery.correct(delivery, task, "implement", "wrong")
            entry = task["metadata"]["sofa"]["delivery"]["history"][-1]
            self.assertEqual((entry["step"], entry["round"], entry["reason"]), ("implement", 0, "wrong"))
            receipt = Path(entry["evidence"])
            self.assertTrue(receipt.is_file())
            self.assertEqual(json.loads(receipt.read_text(encoding="utf8")),
                             {"verification": {"integrity": "sensors-intact"}})
            self.assertEqual(delivery.ledger.calls, [("sofa-test-loop", "1", 2)])


class DeliveryCorrectionPolicy(unittest.TestCase):
    """c10-delivery-loop: a correction past the risk verify_rounds_max still parks at the cap, the round
    counter never resets, and a retryable correction returns the loop to implement."""

    def _delivery(self, tmp, cap):
        instance = Delivery.__new__(Delivery)
        instance.state = Path(tmp)
        instance.actor = "sofa-delivery"
        instance.store = RecordingStore()
        instance.ledger = CountingLedger(cap)
        return instance

    @staticmethod
    def _task(cap, round_):
        return {"id": "sofa-test-loop", "metadata": {"sofa": {
            "delivery": {"round": round_, "cap": cap, "head": "a" * 40, "history": []}}}}

    def test_correction_cap_parks_at_risk_rounds_and_counter_never_resets(self):
        with tempfile.TemporaryDirectory() as tmp:
            delivery = self._delivery(tmp, 2)
            task = self._task(2, 0)
            with mock.patch("sofa.delivery.persist") as persist:
                with mock.patch("sofa.delivery.cursor_labels", return_value=set()):
                    Delivery.correct(delivery, task, "check-build", "unit failure")
                    m = task["metadata"]["sofa"]
                    self.assertEqual(m["next_step"], "implement")
                    self.assertEqual(m["delivery"]["round"], 1)
                    self.assertEqual(delivery.ledger.calls, [("sofa-test-loop", "1", 2)])
                    Delivery.correct(delivery, task, "check-build", "unit failure")
                    self.assertEqual(m["delivery"]["round"], 2)
                    Delivery.correct(delivery, task, "check-build", "unit failure")
                    self.assertEqual(m["next_step"], "parked")
                    self.assertIn("Correction limit 2", m["park_reason"])
                    self.assertEqual(m["delivery"]["round"], 2)
                    self.assertEqual(delivery.ledger.calls[-1], ("sofa-test-loop", "3", 2))
                    parked = [call for call in persist.call_args_list
                              if "sofa:q-failed-work" in (call.kwargs.get("add") or [])]
                    self.assertEqual(len(parked), 1)
                    self.assertEqual(persist.call_count, 3)
                    self.assertEqual(m["delivery"]["history"][-1]["cap_source"], "ledger")

    def test_typeerror_ledger_decides_locally_and_records_the_bypass(self):
        with tempfile.TemporaryDirectory() as tmp:
            delivery = self._delivery(tmp, 2)
            delivery.ledger = OrderingLedger()
            task = self._task(2, 0)
            with mock.patch("sofa.delivery.persist"):
                with mock.patch("sofa.delivery.cursor_labels", return_value=set()):
                    Delivery.correct(delivery, task, "check-build", "unit failure")
                    m = task["metadata"]["sofa"]
                    self.assertEqual(m["next_step"], "implement")
                    self.assertEqual(m["delivery"]["round"], 1)
                    self.assertEqual(m["delivery"]["history"][-1]["cap_source"], "delivery")
                    self.assertIn("TypeError", m["delivery"]["history"][-1]["ledger_error"])
                    Delivery.correct(delivery, task, "check-build", "unit failure")
                    self.assertEqual(m["delivery"]["round"], 2)
                    Delivery.correct(delivery, task, "check-build", "unit failure")
                    self.assertEqual(m["next_step"], "parked")
                    self.assertIn("Correction limit 2", m["park_reason"])
                    self.assertEqual(m["delivery"]["round"], 2)
                    self.assertEqual(delivery.ledger.calls[-1], ("sofa-test-loop", "3", 2))

    def test_ledger_that_allows_a_past_cap_round_does_not_get_the_park(self):
        with tempfile.TemporaryDirectory() as tmp:
            delivery = self._delivery(tmp, 2)
            delivery.ledger = PermissiveLedger()
            task = self._task(2, 0)
            with mock.patch("sofa.delivery.persist"):
                with mock.patch("sofa.delivery.cursor_labels", return_value=set()):
                    for _ in range(2):
                        Delivery.correct(delivery, task, "check-build", "unit failure")
                    m = task["metadata"]["sofa"]
                    self.assertEqual(m["delivery"]["round"], 2)
                    Delivery.correct(delivery, task, "check-build", "unit failure")
                    self.assertEqual(m["next_step"], "parked")
                    self.assertIn("Correction limit 2", m["park_reason"])
                    self.assertEqual(m["delivery"]["round"], 2)
                    self.assertEqual(delivery.ledger.calls[-1], ("sofa-test-loop", "3", 2))
                    self.assertEqual(m["delivery"]["history"][-1]["cap_source"], "delivery")


class MergeConflictContract(unittest.TestCase):
    """The merge-conflict step is registered in both lookups the runner consults.

    freeze_delivery builds one bundle per DELIVERY_CONTRACTS key and model_turn reads STEP_KEYS[step]
    when it shapes the answer schema; a contract without a STEP_KEYS entry is a KeyError at dispatch.
    """

    def test_contract_and_answer_shape_are_registered_together(self):
        from sofa.implement import STEP_KEYS

        contract = DELIVERY_CONTRACTS["merge-conflict"]
        self.assertEqual(STEP_KEYS["merge-conflict"], ["outcome", "edits", "reason"])
        for word in ("outcome", "resolved", "unresolvable", "edits", "reason"):
            self.assertIn(word, contract)
        self.assertIn("edits is an array of {path,old,new}", contract)
