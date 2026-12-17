---
schema: 1
id: sofa-ckot64cxdsmzsvmi
title: 'Filed as its own item: pair a baseline and post-change inventory with the…'
type: chore
created: '2026-12-15T10:05:06Z'
author: sofa
source: null
external_ref: sofa:review-finding:edf6ae01b5237df16958b62f50c885904f9bb9982ce443a4b69ed72e10b679f7
links:
- type: discovered-from
  target: sofa-47f35aeb199151639752103425f57bb8
- type: blocks
  target: sofa-wriybmphmctordhn
attachments: []
---

Independently found by the review of sofa-47f35aeb199151639752103425f57bb8 (pull request #179) and filed rather than fixed there.

severity: trivial
attribution: pre-existing-unrelated
location: supplied test_inventory (unittest.loader._FailedTest placeholders incl. tests.sofa.test_implement) vs executed checks
scenario: A reviewer or verifier trusts the collected inventory to prove or disprove collection of a module and draws the wrong conclusion about which cases ran.
expected: The evidence handed to review reflects the branch actually checked, or its staleness is dated so it can be weighed.
observed: The inventory lists many core modules including tests.sofa.test_implement as import-failed placeholders while the executed suite passes 863/863 with the two new cases and both mutation proofs name those cases red-under-mutation; the inventory is stale or from a different collection environment, not from this head.
evidence: checks block (863/863, exit 0) and guard_proofs (proof=pass for C2/C4 with case-name-matched failures) vs test_inventory entries.
suggested fix: Filed as its own item: pair a baseline and post-change inventory with the checks, or regenerate the inventory on the head revision, so collection placeholders cannot mask real coverage.
