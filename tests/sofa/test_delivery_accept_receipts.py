"""Boundary guards for the accept wiring this change touches (c8 must-hold pins).

The change makes Delivery.accept require d["criterion_records"]["head"] == head,
forward the executed criterion records into check_verification, and keep the
unbound-verification-receipt equality loop comparing the reply's model fields
only. The acceptance class for the new wiring lands with the implementation and
is red before it; these guards pin the two promises that already hold at this
revision and must survive it:

* the candidate need keeps refusing a candidate whose stored verify-done reply
  was made against another head, and keeps gating that reply through
  check_verification, under the existing refusal message;
* the receipt equality loop compares the stored run output against the model
  fields of the reply and nothing else.

The guards drive Delivery.accept and assert the refusals and the accepted
outcome, so a harmless rename or reordering inside the function stays green
while the regression each guard names turns red.
"""

import contextlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from sofa import delivery as delivery_module
from sofa.delivery import Delivery

BASE = "a" * 40
HEAD = "b" * 40


def passed(*cids):
    return {
        "integrity": "sensors-intact",
        "criteria": [dict(id=cid, verdict="pass", evidence="suite green on the revision") for cid in cids],
    }


def record(cid, status, exit_):
    return {"id": cid, "status": status, "exit": exit_}


def accept_log(*, verification_head=HEAD, receipt_output=None, exit_code=0):
    """Drive Delivery.accept once against a minimally valid candidate and return its ledger SQL log.

    Only the evidence under test varies: the head the stored verification was made against, the
    run output behind it and the exit code of the stored criterion record. Everything else is the
    smallest fixture accept needs to reach its acceptance decision.
    """
    reply = passed("c8")
    verification = dict(reply, head=verification_head, run="run-verify")
    report = dict(verdict="LGTM", change_risk="low", evidence="read the diff", findings=[],
                  run="run-review")
    tmp = tempfile.mkdtemp()
    check = {"passed": True, "directory": tmp}
    Path(tmp, "manifest.json").write_text(json.dumps(check), encoding="utf8")
    delivery = dict(
        base=BASE, head=HEAD, round=0, protected={},
        proofs=[{"criterion": "c8"}], verification=verification,
        perspectives=["review-behavior"],
        review=dict(verdict="LGTM", head=HEAD, approval_required=False,
                    reports={"review-behavior": report}),
        criterion_records={"head": HEAD, "records": {"c8": record("c8", "executed", exit_code)}},
        precheck=check, merge_check=check, baseline={"directory": tmp})
    sofa = dict(done_criteria=[dict(id="c8", kind="executable",
                                    check="python -m unittest tests.sofa.test_x")],
                delivery=delivery)
    task = dict(id="sofa-x", metadata={"sofa": sofa})
    runs = {
        "run-verify": dict(
            state="done", item="sofa-x", step="verify-done",
            output=json.dumps(reply if receipt_output is None else receipt_output),
            pin=json.dumps({"head": verification_head, "round": 0, "perspective": None})),
        "run-review": dict(
            state="done", item="sofa-x", step="adversarial-review",
            output=json.dumps({k: v for k, v in report.items() if k != "run"}),
            pin=json.dumps({"head": HEAD, "round": 0, "perspective": "review-behavior"})),
    }

    class Db:
        def __init__(self, log):
            self.log = log

        def execute(self, sql, *_args):
            self.log.append(sql)
            return self

        def fetchone(self):
            return None

    class Tx:
        def __init__(self, log):
            self.log = log

        def __enter__(self):
            return Db(self.log)

        def __exit__(self, *_exc):
            return False

    class Ledger:
        def __init__(self):
            self.log = []

        def get(self, run):
            return runs[run]

        def transaction(self):
            return Tx(self.log)

    worker = object.__new__(Delivery)
    worker.state = Path("/ws")
    worker.ledger = Ledger()
    patches = [
        mock.patch.object(delivery_module, "clean", lambda *_a: None),
        mock.patch.object(delivery_module, "files_at", lambda *_a: {}),
        mock.patch.object(delivery_module, "criteria", lambda rows: {r["id"]: r for r in rows}),
        mock.patch.object(delivery_module, "inventory", lambda _report: set()),
        mock.patch.object(delivery_module, "checks_pass", lambda *_a, **_k: True),
        mock.patch.object(delivery_module, "git", lambda *_a, **_k: BASE),
    ]
    with contextlib.ExitStack() as stack:
        for patch in patches:
            stack.enter_context(patch)
        worker.accept(task, Path("/ws/ws"))
    return worker.ledger.log


class CandidateNeedBinding(unittest.TestCase):
    """c8 must hold: missing or stale evidence is still refused by the existing need."""

    def test_candidate_need_binds_the_stored_verification_to_this_head(self):
        with self.assertRaises(Exception):
            accept_log(verification_head="c" * 40)

    def test_candidate_need_keeps_the_existing_refusal_message(self):
        with self.assertRaises(Exception) as caught:
            accept_log(exit_code=2)
        self.assertIn("missing independent verification, protected sensor or LGTM on this candidate",
                      str(caught.exception),
                      "missing or stale evidence must still be refused by the existing need message")


class ReceiptEqualityWidth(unittest.TestCase):
    """The unbound-verification-receipt equality stays model-field-only."""

    def test_bound_receipt_with_stored_head_and_run_fields_is_accepted(self):
        log = accept_log()
        self.assertTrue(any("'accepted'" in sql for sql in log),
                        "a genuinely bound receipt whose stored verification carries head and run "
                        "beside the reply model fields must still be accepted; widening the equality "
                        "to stored state would refuse it")

    def test_receipt_output_differing_from_the_reply_is_refused(self):
        other = {"integrity": "sensors-intact",
                 "criteria": [dict(id="c8", verdict="fail", evidence="stored run disagreed")]}
        with self.assertRaises(Exception):
            accept_log(receipt_output=other)