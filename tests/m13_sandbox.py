import unittest

from m12_sandbox import sandbox_case


class M13Sandbox(unittest.TestCase):
    def test_planning(self):
        sandbox_case("planning_conformance.py", planning=True)
