---
schema: 1
id: sofa-3rqh75es7yhvo237
title: 'File as its own work item: re-collect the recorded test inventory at head
  for…'
type: chore
created: '2026-12-15T18:04:06Z'
author: sofa
source: null
external_ref: sofa:review-finding:2c89583786d5eed45df3383e3fcac76e04cbd5e1ef7d3f910b8b5efedcd8220e
links:
- type: discovered-from
  target: sofa-19b9ff66534553daf4bda144683af10a
- type: duplicates
  target: sofa-ckot64cxdsmzsvmi
attachments: []
---

Independently found by the review of sofa-19b9ff66534553daf4bda144683af10a (pull request #251) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: recorded test_inventory snapshot supplied as review input for task sofa-19b9ff66534553daf4bda144683af10a (lists tests.sofa.test_implement among unittest.loader._FailedTest entries)
scenario: A reviewer or verifier reads the recorded inventory snapshot as the map of what is collected; entries for modules that import and pass fine at head (including tests/sofa/test_implement.py, the module this change touches) appear as _FailedTest placeholders, and the snapshot carries no revision stamp, so nothing distinguishes a stale snapshot from current head.
expected: Inventory evidence used in review reflects the revision under review, or at least carries the revision it was collected at so staleness is visible.
observed: Recorded snapshot contradicts executed evidence: full suite at head e345bd5c passes 1039/1039 with exit 0 and both guard proofs executed cases from tests/sofa/test_implement.py under mutations, so that module imports and collects at head; the snapshot nonetheless lists it as a _FailedTest placeholder. This change adds the stamping primitive (test_inventory_revision) but no recorder is wired to use it, so future snapshots remain stampless.
evidence: Input test_inventory placeholder entries vs checks.unit-tests counts (1039/1039, exit 0) and guard_proofs C1/C3 (pass, 'the guard case failed under the mutation'); head-vs-base diff adds only the new method and case.
suggested fix: File as its own work item: re-collect the recorded test inventory at head for the review record, and wire Worker.test_inventory_revision into whatever persists inventory snapshots so each snapshot records its collecting revision (the capability this change exposes). Must not hold this pull request.
