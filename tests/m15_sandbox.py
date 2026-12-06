import unittest

from m12_sandbox import sandbox_case


class RecoveryDrills(unittest.TestCase):
    def test_restart(self):
        sandbox_case("recovery_conformance.py", delivery=True)
