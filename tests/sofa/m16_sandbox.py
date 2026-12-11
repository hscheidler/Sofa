import unittest

from m12_sandbox import sandbox_case


class ExperimentSandbox(unittest.TestCase):
    def test_offered_work_to_report(self):
        sandbox_case("experiment_conformance.py", delivery=True)
