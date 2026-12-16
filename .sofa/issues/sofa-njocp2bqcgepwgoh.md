---
schema: 1
id: sofa-njocp2bqcgepwgoh
title: None as a code change; environment fix belongs to the inventory-collection…
type: chore
created: '2026-12-15T09:32:04Z'
author: sofa
source: null
external_ref: sofa:review-finding:160723a643ad61104f4dbec9deebaa394c93081b830447acf83284f31c9d484d
links:
- type: discovered-from
  target: sofa-ca2aaa141a7b577934abeea61104f32b
- type: duplicates
  target: sofa-j6cd6cvc3o7lxtpl
attachments: []
---

Independently found by the review of sofa-ca2aaa141a7b577934abeea61104f32b (pull request #155) and filed rather than fixed there.

severity: trivial
attribution: pre-existing-unrelated
location: test inventory collection run (runner tooling), placeholder for tests/sofa/test_prove_guards_pending_stale_drop.py and ~50 other modules
scenario: A reader judging coverage from the test inventory alone sees the new pinning module (and test_implement) as unimportable and may conclude the pins do not run.
expected: A collection run whose purpose is enumerating the candidate tree's cases should import them in the same environment as the suite command, so guard cases appear collected rather than as placeholders.
observed: The inventory run marks import-failure placeholders for modules the same runner proves executable elsewhere in the same verification, so the inventory alone understates the collected surface.
evidence: test inventory lists the new module and ~50 other sofa modules as unittest.loader._FailedTest while the same runner's full-suite run (912/912) and seven executed mutation proofs require those modules to import and run; noted as an environment artifact in the verification record and discounted there.
suggested fix: None as a code change; environment fix belongs to the inventory-collection tooling, already recorded as a wanted improvement in the verification retrospective. Recorded here so the placeholder pattern is not misread later as missing coverage.
