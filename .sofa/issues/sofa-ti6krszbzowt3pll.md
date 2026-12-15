---
schema: 1
id: sofa-ti6krszbzowt3pll
title: 'File its own work item on the runner inventory collector: collect with the
  same…'
type: chore
created: '2026-12-14T07:46:15Z'
author: sofa
source: null
external_ref: sofa:review-finding:c08c8ffd356580630d6e9c4d07c117240c98fb016bd5ec9788f1672b92937dec
links:
- type: discovered-from
  target: sofa-bd2735750d3815b32d115aefb99555cd
- type: blocks
  target: sofa-p3wgdmmzq36z2py7
- type: duplicates
  target: sofa-cuam2cb7r2zmde42
attachments: []
---

Independently found by the review of sofa-bd2735750d3815b32d115aefb99555cd (pull request #132) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: runner test-inventory collector, not in this diff (supplied test_inventory rows unittest.loader._FailedTest.* vs checks entry unit-tests)
scenario: A reviewer reads the supplied test inventory to reason about coverage and sees about 40 modules as unittest.loader._FailedTest rows (for example tests.sofa.test_runner, tests.sofa.test_implement, tests.ottoman.test_store) while the executed unfiltered suite in the same change passes 725/725.
expected: The inventory reflects what the pinned check command (PYTHONPATH=src python -m unittest discover -s tests -t . -p 'test_*.py') collects: modules that import and run in the executed check appear as collected rows, not loader failures.
observed: About 40 modules are marked import failures although the executed run imports and passes them (suite delta 723->725 proves the new tests.sofa.test_promote cases ran); the verify step had to re-derive coverage from the suite delta to avoid reading healthy modules as missing.
evidence: Supplied test_inventory rows prefixed unittest.loader._FailedTest. versus checks unit-tests passed=true counts {passed:725,total:725}; verification.coverage records the same collector discrepancy.
suggested fix: File its own work item on the runner inventory collector: collect with the same import environment as the pinned check (PYTHONPATH=src) and record each module's collection error text beside any _FailedTest row so inventory and executed-suite evidence agree; check = run collector and discover in one environment and diff the collected module sets.
