---
schema: 1
id: sofa-uuwr4evf5k2kvrml
title: 'File a separate work item: make the inventory capture run in the same…'
type: chore
created: '2026-12-15T18:55:25Z'
author: sofa
source: null
external_ref: sofa:review-finding:11583023995d683d46268361a1a04604f551cf4c0b682d6e7bb25daa10c0b278
links:
- type: discovered-from
  target: sofa-b09d2b26b7ea361bbd80435f6026b6a6
- type: duplicates
  target: sofa-exwmutgkgsw3yk6o
attachments: []
---

Independently found by the review of sofa-b09d2b26b7ea361bbd80435f6026b6a6 (pull request #256) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: process runner test-inventory capture (generator not supplied to this review); observed in the task's test_inventory rows, e.g. unittest.loader._FailedTest.tests.sofa.test_gateway_price_headroom, tests.sofa.test_store, tests.sofa.test_report — roughly ninety of the listed module rows are _FailedTest entries while sibling modules enumerate full case ids
scenario: Any verify or review step that resolves unittest criteria through the supplied test_inventory: modules that fail to import in the capture environment appear as unittest.loader._FailedTest rows instead of per-case ids, so a criterion naming a case in such a module cannot be matched to collected evidence directly and the reviewer must infer pass/fail from the full-suite delta and loader semantics (a loader error would turn the discover run red).
expected: The test inventory should reflect the same environment as the recorded checks (PYTHONPATH=src discover) and enumerate collected case ids per module, so every executable criterion resolves against an explicit per-case row.
observed: About a third of the inventory rows are _FailedTest module entries and the new guard file appears as a bare module id with no case enumeration, while other modules list full TestCase.method ids; the verify step for this task had to score c1-c6 by suite-delta inference instead of direct inventory lookup.
evidence: test_inventory array of this task input; verification.handover.decided of the verify run records the same ambiguity and the delta inference (1092/1092 baseline vs 1097/1097 head).
suggested fix: File a separate work item: make the inventory capture run in the same environment as the recorded checks and record per-case ids with loader status per module; the check is to inspect the inventory generator, confirm the capture command's env, and re-capture an inventory with zero _FailedTest rows for modules that pass under the check command.
