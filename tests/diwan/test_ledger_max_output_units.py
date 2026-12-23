"""Regression guards for the metering receipt's booked max_output operand at settle.

Pinned operand: the mismatch condition ``output_tokens > q["max_output"]`` in
Ledger.settle (src/diwan/__init__.py:530-532). A settle receipt whose output
exceeds the maximum booked by begin_request must refuse with 'unexpected
identity or usage' even when the input stays within its booked maximum, a
receipt charging more input than booked must still refuse, and a receipt at
exactly the booked maximum (10, 256) must settle. The guards state the
metering contract, never today's output, so dropping the output operand,
dropping the input operand, or over-tightening the comparison to >= each
fails its own case.
"""

import tempfile
import unittest
from pathlib import Path

from diwan import Ledger, Refused


def model(name):
    return dict(provider="strata", model=name, version="fixture", options={},
                input_usd_per_token=0, output_usd_per_token=0, max_output_tokens=1000)


PRIMARY = model("out-fixture")


def pin(item="out"):
    return {"item": item, "family": "parent", "step": "implement", "routes": [PRIMARY],
            "reserve_usd": .2, "tokens": 1000, "iterations": 3}


class MaxOutputUnitsTests(unittest.TestCase):
    """C1 and C3 sensors for the settle max-output operand.

    test_settle_refuses_real_output_above_the_booked_maximum guards C1: the
    output operand stays in the mismatch condition.
    test_settle_input_above_the_booked_maximum_still_refuses and
    test_settle_at_the_exact_booked_maximum_settles guard C3: the comparison
    keeps the input operand and is neither inverted nor over-tightened past
    the exact booked maximum.
    """

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "ledger.sqlite"
        self.ledger = Ledger.create(self.path, .11, .22)
        self.addCleanup(self.ledger.close)  # the reused connection holds the file until it is closed

    def booked_request(self):
        run = self.ledger.admit([pin()])
        return run, self.ledger.begin_request(run, PRIMARY, 10, 256)

    def test_settle_refuses_real_output_above_the_booked_maximum(self):
        # C1: output 257 above the booked 256 refuses even though the input
        # stays within its booked 10. Mutation that must fail this case: the
        # settle mismatch line drops ``output_tokens > q["max_output"]``.
        run, rid = self.booked_request()
        with self.assertRaisesRegex(Refused, "unexpected identity or usage"):
            self.ledger.settle(rid, rid, PRIMARY, 10, 257)

    def test_settle_at_the_exact_booked_maximum_settles(self):
        # C3 boundary: (10, 256) sits exactly at the booked maxima and settles
        # without exception. Mutation that must fail this case: the mismatch
        # comparison is tightened to >= so the exact maximum is refused.
        run, rid = self.booked_request()
        self.ledger.settle(rid, rid, PRIMARY, 10, 256)
        self.assertEqual(self.ledger.usage(run)[0]["state"], "settled")

    def test_settle_input_above_the_booked_maximum_still_refuses(self):
        # C3: input 11 above the booked 10 with output within its booked 256
        # still refuses. Mutation that must fail this case: the mismatch line
        # drops ``input_tokens > q["max_input"]``, keeping only the output
        # operand.
        run, rid = self.booked_request()
        with self.assertRaisesRegex(Refused, "unexpected identity or usage"):
            self.ledger.settle(rid, rid, PRIMARY, 11, 256)
