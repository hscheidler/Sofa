import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sofa.runner import FIELDS, REPORT_CONTRACT, validate_report


def report():
    value = {block: {key: "none" for key in keys} for block, keys in FIELDS.items()}
    value["retrospective"]["cheaper"] = "unsure"
    return value


class OutputContractTests(unittest.TestCase):
    def test_retrospective_cheaper_must_be_in_the_contract_enum(self):
        self.assertIn("retrospective", REPORT_CONTRACT)
        validate_report(report())
        for invalid in ("", "maybe", "YES", None):
            value = report()
            value["retrospective"]["cheaper"] = invalid
            with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError, "retrospective[.]cheaper"):
                validate_report(value)

    def test_extra_fields_are_accepted(self):
        value = report()
        value["handover"]["extra"] = {"unused": True}
        validate_report(value)


    def test_classify_without_assessment_is_refused_by_name(self):
        from sofa.ledger import Refused
        from sofa.planning import checked_output
        policy = {"ranks": {}, "severity": {}, "diagnostic_limit": 1}
        item = {"metadata": {"sofa": {"work_class": "enhancement"}}}
        with self.assertRaisesRegex(Refused, "assessment"):
            checked_output({"step": "classify", "policy": policy}, item, {}, {})
        with self.assertRaisesRegex(Refused, "assessment"):
            checked_output({"step": "classify", "policy": policy}, item, {"assessment": []}, {})


if __name__ == "__main__":
    unittest.main()
