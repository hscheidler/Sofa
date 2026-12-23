import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from sofa import candidate_checks, delivery as delivery_module


def _inventory_xml(path, cases):
    rows = "".join(
        "<TestCase><Name>%s</Name><SourceInfo><File>%s</File></SourceInfo></TestCase>" % case
        for case in cases)
    path.write_text("<Catch2TestRun>%s</Catch2TestRun>" % rows, encoding="utf8")


class CandidateEvidenceBoundaryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def _report(self):
        directory = self.root / "checks"
        directory.mkdir(parents=True)
        cases = (("test_alpha", "src/sofa/delivery.py"),
                 ("test_beta", "tests/sofa/test_delivery.py"))
        report = {"directory": str(directory), "checks": []}
        _inventory_xml(directory / "unit-inventory.xml", cases)
        (directory / "manifest.json").write_text(json.dumps(report), encoding="utf8")
        return report, cases

    def test_typed_evidence_is_parsed_in_candidate_checks_and_consumed_by_delivery(self):
        report, cases = self._report()
        for name in ("inventory_evidence", "check_evidence", "proof_evidence"):
            self.assertTrue(
                hasattr(candidate_checks, name),
                "candidate_checks must expose typed evidence helper: " + name)

        inventory = candidate_checks.inventory_evidence(report)
        self.assertIsInstance(inventory, candidate_checks.TestInventory)
        self.assertEqual(set(name for name, _ in cases), inventory.names)
        self.assertEqual(cases, tuple(inventory.cases))

        manifest = candidate_checks.check_evidence(report)
        self.assertIsInstance(manifest, candidate_checks.CheckEvidence)
        self.assertEqual(report, manifest.manifest)

        proof = {"directory": str(self.root / "proof"), "checks": [
            {"exit": 0, "diagnostics": []},
            {"exit": 0, "diagnostics": []},
            {"exit": 1, "diagnostics": [], "counts": {"total": 2, "passed": 1, "failed": 1},
             "guard_probe": {"exit": 1, "counts": {"total": 1, "failed": 1}}},
        ]}
        evidence = candidate_checks.proof_evidence(proof)
        self.assertIsInstance(evidence, candidate_checks.ProofEvidence)
        self.assertTrue(evidence.proven)
        self.assertEqual({"total": 2, "passed": 1, "failed": 1}, evidence.counts)
        self.assertEqual({"total": 1, "failed": 1}, evidence.probe_counts)
        self.assertEqual(str(Path(proof["directory"]) / "unit-tests.log"), evidence.location)

        weak = json.loads(json.dumps(proof))
        weak["checks"][-1]["guard_probe"]["counts"] = {"total": 1, "failed": 0}
        self.assertFalse(candidate_checks.proof_evidence(weak).proven)

        with mock.patch.object(
                delivery_module, "inventory_evidence",
                return_value=candidate_checks.TestInventory((("patched_case", "src/patched.py"),))):
            self.assertEqual({"patched_case"}, delivery_module.inventory(report))

        source = Path(delivery_module.__file__).read_text(encoding="utf8")
        for artifact in ("unit-inventory.xml", "manifest.json", "unit-tests.log"):
            self.assertNotIn(artifact, source,
                             "delivery still parses candidate_checks artifact: " + artifact)
