---
schema: 1
id: sofa-smxm3movxa5cghvl
title: Regenerate the inventory with the suite's import path set (PYTHONPATH=src)
  and…
type: chore
created: '2026-12-12T23:52:55Z'
author: sofa
source: null
external_ref: sofa:review-finding:e95abf3a3dd6355699ecefe093f70c4cd08f84a7fe718d18470934c7051ca784
links:
- type: discovered-from
  target: sofa-29482e311368680870728af93755704e
- type: duplicates
  target: sofa-cuam2cb7r2zmde42
attachments: []
---

Independently found by the review of sofa-29482e311368680870728af93755704e (pull request #70) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: Runner test inventory: tests.sofa.test_dashboard listed only as unittest.loader._FailedTest.tests.sofa.test_dashboard; ~30 further modules (tests.ottoman.test_store, the tests.sofa.test_controller_* set, etc.) carry the same row shape
scenario: An auditor or a later round reads the inventory to confirm per-case coverage of the new acceptance cases and finds only module-level _FailedTest rows.
expected: The inventory lists both dashboard cases by dotted name with their pass state, so the evidence ledger is checkable without re-deriving execution.
observed: No per-case rows exist for the acceptance set. The executed run (409/409 passed, exit 0) excludes _FailedTest placeholders from that run, so both cases did run; the rows look like an inventory pass generated without the import path, and pre-existing modules share the row shape, so this is not caused by this change.
evidence: Supplied test_inventory versus the runner check 'PYTHONPATH=src python -m unittest discover -s tests -t . -p test_*.py' counts {passed:409,total:409}; the verification step scored C5/C9 pass on executed evidence with the same caveat.
suggested fix: Regenerate the inventory with the suite's import path set (PYTHONPATH=src) and record per-case rows; confirm tests.sofa.test_dashboard then lists its two cases instead of a _FailedTest placeholder.
