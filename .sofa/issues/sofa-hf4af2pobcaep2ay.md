---
schema: 1
id: sofa-hf4af2pobcaep2ay
title: 'File its own work item: determine why stale inventories reach verify/review…'
type: chore
created: '2026-12-15T18:34:30Z'
author: sofa
source: null
external_ref: sofa:review-finding:8e6ae78bb291d17fa4a1f6446ce5ddc0bfdee0b17195eb3d46d5c031464273af
links:
- type: discovered-from
  target: sofa-b772952f3d175b5b296fe595394464d6
- type: blocks
  target: sofa-xf5y2cj72yc2v5i5
attachments: []
---

Independently found by the review of sofa-b772952f3d175b5b296fe595394464d6 (pull request #252) and filed rather than fixed there.

severity: unknown
attribution: pre-existing-unrelated
location: runner test-inventory collection feeding the verify/review input payload (observed in this run's test_inventory; not in this diff)
scenario: A verify-done or review step receives test_inventory listing modules such as tests.sofa.test_implement, tests.sofa.test_storage, tests.sofa.test_planner as unittest.loader._FailedTest placeholders while those modules collect and pass in the live suite.
expected: The evidence inventory reflects the tree under review, or carries a stamp that lets the receiving step detect staleness and recollect or route around it.
observed: The supplied snapshot lists numerous _FailedTest placeholder ids for modules that collect fine at head (suite 1127/1127 including the new case in tests.sofa.test_implement); the verification record had to route around the snapshot using the executed mutation proof and the green suite instead. The stamp this change begins storing at collection sites is the natural freshness signal for detecting exactly this, but it is not yet consumed on this path.
evidence: This run's test_inventory payload (placeholder entries vs. the executed green suite and the +1 count attributable to the new case in tests/sofa/test_implement.py); verification record for C4 documents the same staleness and the routed-around decision.
suggested fix: File its own work item: determine why stale inventories reach verify/review inputs (snapshot carried across revisions), record the deciding check (compare snapshot stamp against current head revision), and consume the test_inventory_revision stamp delivered by this change to detect and recollect stale snapshots.
