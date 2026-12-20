---
schema: 1
id: sofa-j6cd6cvc3o7lxtpl
title: Collect the test inventory with the same environment as the unit-tests check…
type: chore
created: '2026-12-15T07:56:09Z'
author: sofa
source: null
external_ref: sofa:review-finding:9dc04832a8fbfdeb1f368161c14b9c033b0fd6823a066747a4d1a5f1f5856543
links:
- type: discovered-from
  target: sofa-df1d14558bbf46cbeb2239c76866e8a4
- type: duplicates
  target: sofa-cuam2cb7r2zmde42
- type: blocks
  target: sofa-xkzy2o3fzvpuvfli
attachments: []
---

Independently found by the review of sofa-df1d14558bbf46cbeb2239c76866e8a4 (pull request #160) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: process-runner test-inventory collection (collector source not supplied); observed as unittest.loader._FailedTest entries for ~40 tests.sofa.* modules in the review inputs' test_inventory
scenario: Any implement-verification or review step receives the test inventory collected without PYTHONPATH=src: every sofa test module importing src packages appears as unittest.loader._FailedTest and cannot serve as evidence for per-module criteria.
expected: Inventory collection uses the same environment as the executed unit-tests check (PYTHONPATH=src), so collected module ids reflect loadable, runnable cases, or the collection environment is recorded alongside the inventory.
observed: Inventory lists unittest.loader._FailedTest.tests.sofa.test_dashboard and ~40 other tests.sofa.* loader failures, while the executed check PYTHONPATH=src python -m unittest discover -s tests -t . -p 'test_*.py' passes 761/761: the same modules load and pass there.
evidence: Supplied test_inventory entries (unittest.loader._FailedTest.tests.sofa.test_dashboard, ..._FailedTest.tests.sofa.test_runner, and similar) contrasted with checks[name=unit-tests] counts {passed:761,total:761}, exit 0; loader failures would have failed that run.
suggested fix: Collect the test inventory with the same environment as the unit-tests check (prepend PYTHONPATH=src to the discover command) or record the collection environment with the inventory so consumers can distinguish environment loader failures from real ones. Does not hold this change.
