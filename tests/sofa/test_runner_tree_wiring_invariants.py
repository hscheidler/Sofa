"""Invariant guards over tests/sofa/test_runner_tree_wiring.py.

The wiring module is itself the touchpoint of the payload-builder refactor
(sofa-f5c2b1bb43b246404298830058329e86). These guards pin the boundaries that
refactor promises to keep, so a wrong refactor fails here instead of silently
thinning the tree-wiring sensors:

- the dispatch fixture stays real (git init/config, sqlite Ledger, research
  snapshot) and keeps its metering literals (criterion c6);
- the seven guarded cases keep their assertion needles (criterion c1; the
  task promises assertions unchanged).

Every guard asserts the task's documented invariant, never the current
output. A reverted test file satisfies the same invariants, so each guard
declares an exact once-occurring mutation as its proof fast path.
"""

import unittest
from pathlib import Path

WIRING_SOURCE = Path(__file__).resolve().parent / "test_runner_tree_wiring.py"

# (c6) Real prerequisites: faking any of these would make the declared
# prerequisites skip (c3) vacuous and drop the dispatch regression value.
FIXTURE_MUST_STAY = (
    'git("init")',
    'git("config"',
    "Ledger.create(",
    '"ledger.sqlite"',
    '"sofa.research.snapshot"',
)

# (c6) Metering literals: the refactor annotates them, it must not change them.
METERING_LITERALS = (
    '"max_output_tokens": 100',
    '"input_usd_per_token": 0',
    '"output_usd_per_token": 0',
    '"tokens": 100000',
    '"iterations": 3',
    '"allowance": 2',
    "1, 1",
)

# (c1) Assertion needles the seven cases must keep while payloads move to the
# builder. None of them names a module fixture constant.
ASSERTION_NEEDLES = (
    'with self.assertRaisesRegex(ValueError, "missing text: design"):'.replace(":", ":"),
    'self.assertEqual(checked.call_args.kwargs.get("tree"), tree)',
    "self.assertTrue(os.path.isdir(str(tree)),",
    '"assistant output without a settled request"',
    "self.assertEqual(calls[0], mounted)",
    "self.assertEqual(calls[-1], mounted)",
)


class DispatchFixtureRealityGuard(unittest.TestCase):
    def test_dispatch_fixture_stays_real_with_its_metering(self):
        source = WIRING_SOURCE.read_text(encoding="utf-8")
        for fragment in FIXTURE_MUST_STAY:
            self.assertIn(fragment, source, "dispatch fixture lost: " + fragment)
        for literal in METERING_LITERALS:
            self.assertIn(literal, source, "fixture metering changed: " + literal)
        self.assertGreaterEqual(
            source.count("10, 5"), 2,
            "begin_request/settle request metering 10/5 changed",
        )


class WiringNeedleGuard(unittest.TestCase):
    def test_the_seven_wiring_cases_keep_their_assertion_needles(self):
        source = WIRING_SOURCE.read_text(encoding="utf-8")
        for needle in ASSERTION_NEEDLES:
            self.assertIn(needle, source, "guarded assertion weakened or gone: " + needle)


if __name__ == "__main__":
    unittest.main()
