import copy
import tempfile
import unittest
from pathlib import Path

from sofa.baseline import CRC_BLOB, CRC_CASE, CRC_PATH, CRC_REASON, allowed_crc_skip
from sofa.candidate_checks import COMMANDS, checks_pass
from sofa.delivery import check_verification, review_result
from diwan import Refused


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
