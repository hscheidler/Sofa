"""Guards for the retrospective scan contract.

The guarded module is created by the later implement step, so every case
imports it lazily inside the case body: collecting this file never breaks
the suite before the change exists. At the protection base the module is
absent and each case fails on its absent-contract message; that red state
is what the runner diffs against head.
"""

import unittest


def _load(case):
    try:
        from sofa.self_improvement import scan
    except ImportError:
        case.fail(
            "sofa.self_improvement.scan is absent: "
            "the scan contract is not implemented yet"
        )
    return scan


def _retro(**overrides):
    """One published retrospective: blurb fields; 'none' means no finding."""
    base = {
        "step": "plan-tasks",
        "fit": "none",
        "missing": "none",
        "wanted": "none",
        "cost": "none",
        "friction": "none",
        "cheaper": "none",
        "notes": "none",
    }
    base.update(overrides)
    return base


class ScanGuards(unittest.TestCase):
    """One case per done criterion: c1 basic, c2 idempotent, c8 purity."""

    def test_c1_scan_basic(self):
        scan = _load(self)
        empty = scan([], {}, 50)
        self.assertEqual(empty["findings"], [])
        self.assertEqual(empty["next_watermarks"], {})
        fields = {
            "missing": "read the same file twice in one sitting",
            "wanted": "cite file:line for every claim",
            "friction": "the rule forced a second full-suite run",
            "cost": "effort went into re-deriving one decision",
            "cheaper": "unsure",
        }
        one = scan([_retro(**fields)], {}, 50)["findings"]
        two = scan([_retro(**fields), _retro(**fields)], {}, 50)["findings"]
        self.assertGreaterEqual(len(two), 1)
        self.assertEqual(len(one), len(two))

    def test_c2_scan_idempotent(self):
        scan = _load(self)
        retros = [
            _retro(missing="the plan named a file the tree does not have"),
            _retro(wanted="name the rejected option beside each decision"),
        ]
        first = scan(retros, {}, 50)
        self.assertGreaterEqual(len(first["findings"]), 1)
        second = scan(retros, first["next_watermarks"], 50)
        self.assertEqual(second["findings"], [])
        self.assertEqual(second["next_watermarks"], first["next_watermarks"])

    def test_c8_security(self):
        scan = _load(self)
        # Retro text is data: a wrong implementation that evaluates it dies here.
        sneaky = scan([_retro(missing="1/0")], {}, 50)
        self.assertIsInstance(sneaky["findings"], list)
        long_text = "x" * 3000
        bounded = scan([_retro(missing=long_text)], {}, 50)["findings"]
        self.assertGreaterEqual(len(bounded), 1)
        for finding in bounded:
            self.assertLessEqual(len(str(finding.get("title", ""))), 120)
            body = finding.get("description", finding.get("body", ""))
            self.assertLessEqual(len(str(body)), 1000)
        many = [
            _retro(missing=f"distinct finding number {number}")
            for number in range(6)
        ]
        self.assertLessEqual(len(scan(many, {}, 3)["findings"]), 3)
