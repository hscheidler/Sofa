"""Delivery sandbox drills. Host-only; operator accepted residual risk."""

import unittest

from m12_sandbox import sandbox_case


class M14Sandbox(unittest.TestCase):
    def test_candidate_delivery(self):
        sandbox_case("delivery_conformance.py", delivery=True)
        sandbox_case("recovery_conformance.py", delivery=True)
