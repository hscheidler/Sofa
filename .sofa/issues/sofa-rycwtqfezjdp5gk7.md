---
schema: 1
id: sofa-rycwtqfezjdp5gk7
title: File a work item to reproduce the inventory collection (import each tests…
type: chore
created: '2026-12-13T10:10:54Z'
author: sofa
source: null
external_ref: sofa:review-finding:492196dde93ff40b422fd7a2018127468995ac07116628d2ba2c27f3185b81c7
links:
- type: discovered-from
  target: sofa-e6768c5d7df0f6e65fa5201b44bd18ae
- type: duplicates
  target: sofa-cuam2cb7r2zmde42
attachments: []
---

Independently found by the review of sofa-e6768c5d7df0f6e65fa5201b44bd18ae (pull request #87) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: Test inventory supplied to guards: ~30 modules listed as unittest.loader._FailedTest (including tests.sofa.test_controller_retry, tests.sofa.test_storage, tests.sofa.test_recovery) while the same cases run green under unittest discover
scenario: The runner's inventory collection imports test modules and fails on ~30 of them; guards and reviewers then find no per-case inventory rows for those modules even though the suite collects and passes.
expected: The inventory lists real cases for every module that unittest discover collects (566 green, exit 0).
observed: Inventory entries for ~30 modules are loader-failure artifacts, not cases; per-case evidence for this change's guards had to be adjudicated from supplied sources plus aggregate counts instead.
evidence: Supplied test_inventory (entries named unittest.loader._FailedTest.tests.*) read against unit-tests counts 566/566 exit 0 and the c13 guard evidence noting the artifact; the implementer retrospective records the same friction.
suggested fix: File a work item to reproduce the inventory collection (import each tests module in the runner's environment), capture the failing import for the ~30 artifact modules, and repair generation so per-case rows appear; record that failing import as the check.
