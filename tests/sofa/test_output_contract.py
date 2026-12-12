import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from sofa.runner import FIELDS, REPORT_CONTRACT, validate_report


def report():
    value = {block: {key: "none" for key in keys} for block, keys in FIELDS.items()}
    value["retrospective"]["cheaper"] = "unsure"
    return value


class OutputContractTests(unittest.TestCase):
    def test_retrospective_cheaper_normalizes_within_the_contract_enum(self):
        self.assertIn("retrospective", REPORT_CONTRACT)
        validate_report(report())
        for invalid in ("maybe", "YES", ""):
            value = report()
            value["retrospective"]["cheaper"] = invalid
            validate_report(value)
            self.assertEqual(value["retrospective"]["cheaper"], "unsure", invalid)
        for nonstring in (None, 5):
            value = report()
            value["retrospective"]["cheaper"] = nonstring
            with self.subTest(nonstring=nonstring), self.assertRaisesRegex(ValueError, "retrospective[.]cheaper"):
                validate_report(value)

    def test_extra_fields_are_accepted(self):
        value = report()
        value["handover"]["extra"] = {"unused": True}
        validate_report(value)


    def test_classify_without_assessment_is_refused_by_name(self):
        from diwan import Refused
        from sofa.planning import checked_output
        policy = {"ranks": {}, "severity": {}, "diagnostic_limit": 1}
        item = {"metadata": {"sofa": {"work_class": "enhancement"}}}
        with self.assertRaisesRegex(Refused, "assessment"):
            checked_output({"step": "classify", "policy": policy}, item, {}, {})
        with self.assertRaisesRegex(Refused, "assessment"):
            checked_output({"step": "classify", "policy": policy}, item, {"assessment": []}, {})


if __name__ == "__main__":
    unittest.main()
