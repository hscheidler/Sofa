"""Regression guards for diwan's metered max_input bounds and settle usage quarantine."""

import tempfile
import unittest
from pathlib import Path

from diwan import Ledger, Refused


def token_estimate(text):
    """Mirror of the documented ceil seam: one token per four bytes, rounded up."""
    return (len(text) + 3) // 4


ROUTE = {"provider": "strata", "model": "local-metered", "version": "v1", "options": {},
         "input_usd_per_token": 0, "output_usd_per_token": 0, "max_output_tokens": 256}


class MaxInputUnitsTests(unittest.TestCase):
    """Fitting token estimates are booked; settle stays within the booked bounds."""

    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        path = Path(holder.name) / "ledger.db"
        Ledger.create(path, 2500, 2500)
        self.ledger = Ledger(path)
        self.addCleanup(self.ledger.close)

    def reserve(self, tokens=2500):
        pin = {"item": "sofa-d7da11af", "family": "dev", "step": "implement", "tokens": tokens,
               "iterations": 2, "reserve_usd": "0", "routes": [dict(ROUTE)]}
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
