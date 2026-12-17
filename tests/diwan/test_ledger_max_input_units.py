"""Regression guards for diwan's metered max_input bounds and settle usage quarantine."""

import tempfile
import unittest
from pathlib import Path

from diwan import Ledger, Refused


def token_estimate(text):
    """Mirror of the gateway's documented ceil seam: one token per three bytes, rounded up."""
    return (len(text) + 2) // 3


ROUTE = {"provider": "strata", "model": "local-metered", "version": "v1", "options": {},
         "input_usd_per_token": 0, "output_usd_per_token": 0, "max_output_tokens": 256}


class MaxInputUnitsTests(unittest.TestCase):
    """Fitting token estimates are booked; settle stays within the booked bounds."""

    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        path = Path(holder.name) / "ledger.db"
        # soft and hard are equal here: the scenario only needs one pool cap, but the roles stay named.
        Ledger.create(path, soft=2500, hard=2500)
        self.ledger = Ledger(path)
        self.addCleanup(self.ledger.close)

    def reserve(self, tokens=2500, iterations=2):
        pin = {"item": "sofa-d7da11af", "family": "dev", "step": "implement", "tokens": tokens,
               "iterations": iterations, "reserve_usd": "0", "routes": [dict(ROUTE)]}
        return self.ledger.admit([pin])

    def test_4000_byte_prompt_admitted_against_2500_token_reserve(self):
        run = self.reserve()
        booked = self.ledger.begin_request(run, dict(ROUTE), token_estimate("x" * 4000), None)
        self.assertTrue(booked)
        self.ledger.not_sent(booked)
        with self.assertRaises(Refused) as refused:
            self.ledger.begin_request(run, dict(ROUTE), token_estimate("x" * 10000), 256)
        self.assertIn("request exceeds step reservation", str(refused.exception))

    def test_settle_refuses_real_input_above_the_booked_maximum(self):
        run = self.reserve()
        booked = self.ledger.begin_request(run, dict(ROUTE), 1000, 256)
        with self.assertRaises(Refused) as refused:
            self.ledger.settle(booked, "receipt-1", dict(ROUTE), 1001, 0)
        self.assertIn("unexpected identity or usage", str(refused.exception))

    def test_1100_token_prompt_plus_256_output_admitted_in_2500_token_run(self):
        # iterations=3 leaves one admission slot past the two fitting bookings, so the final refusal comes
        # from the reservation bound and not from the iteration limit. Each not_sent releases its pending
        # slot before the next call: a refused attempt must start from a free slot, or the refusal would
        # come from the pending-request check instead of the bound the assertion message names.
        run = self.reserve(iterations=3)
        # 4000 bytes at the documented ceil seam is 1334 tokens; 4400 bytes is its 1467-token ceiling.
        # Both fit a 2500-token run once the 256-token output reservation is added.
        for byte_count in (4000, 4400):
            booked = self.ledger.begin_request(run, dict(ROUTE), token_estimate("x" * byte_count), 256)
            self.assertTrue(booked)
            self.ledger.not_sent(booked)
        with self.assertRaises(Refused) as refused:
            self.ledger.begin_request(run, dict(ROUTE), 2500, 256)
        self.assertIn("request exceeds step reservation", str(refused.exception))
