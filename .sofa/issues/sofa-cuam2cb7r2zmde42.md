---
schema: 1
id: sofa-cuam2cb7r2zmde42
title: 'File as its own work item, never part of this pull request: run inventory…'
type: chore
created: '2026-12-12T17:06:50Z'
author: sofa
source: null
external_ref: sofa:review-finding:9db25ce95d7ed737e4984075f2d5e2b75278497d724f885677a811a78a245034
links:
- type: discovered-from
  target: sofa-f42d4cdd353d41f85a25ed960b317be6
attachments: []
---

Independently found by the review of sofa-f42d4cdd353d41f85a25ed960b317be6 and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: test-inventory collection environment: ~32 modules recorded as unittest.loader._FailedTest, incl. tests.sofa.test_runner, tests.sofa.test_planner, tests.sofa.test_gateway_admin
scenario: Every inventory collection run lists all diwan-importing test modules as loader failures while the executed suite (PYTHONPATH=src) passes 429/429.
expected: The collector resolves the same imports as the executed suite, so inventory rows reflect real per-case results instead of loader placeholders.
observed: Collector rows are _FailedTest placeholders for modules this change does not touch as well; the executed unit-tests command exited 0 with counts {passed:429,total:429}, failures [] — a systematic environmental import failure, not change-attributable.
evidence: test_inventory rows in the inputs versus checks[unit-tests].counts {passed:429,total:429} with failures [].
suggested fix: File as its own work item, never part of this pull request: run inventory collection with PYTHONPATH=src (the executed suite's path) or record the environmental cause on the inventory.
