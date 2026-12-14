---
schema: 1
id: sofa-2hdbqt4ar4oovxsg
title: 'File its own item on the runner''s inventory collection: collect (or recollect…'
type: chore
created: '2026-12-13T06:44:36Z'
author: sofa
source: null
external_ref: sofa:review-finding:ea68a6e914118599e401bb4c59a4b0de3fa9bb9ab44e88f9ffe55a863db9155e
links:
- type: discovered-from
  target: sofa-40e50451b49871f9f47fcadeafe27642
- type: blocks
  target: sofa-7ditkeogbabyef6g
- type: duplicates
  target: sofa-cuam2cb7r2zmde42
attachments: []
---

Independently found by the review of sofa-40e50451b49871f9f47fcadeafe27642 (pull request #82) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: test inventory snapshot in this review input (collector source not supplied); placeholder rows for e.g. unittest.loader._FailedTest.tests.sofa.test_runner, tests.sofa.test_implement_sources and roughly 36 further modules
scenario: An implementer or reviewer opens the step's test inventory to map collected cases to done criteria and trusts its rows.
expected: Inventory rows resolve to real collected cases consistent with the executed suite; placeholder import-failure rows would fail that run, and it passed 547/547.
observed: Many module rows are unittest.loader._FailedTest placeholders while the runner-executed discover run passed 547/547 with exit 0, so per-case confirmation had to detour through the guard proofs and the green suite instead of the inventory.
evidence: Placeholder rows listed directly in the supplied inventory; checks[] unit-tests passed=547 total=547 exit=0; guard proofs for C1-C4/C8 executed against collected cases and all pass. Pre-existing modules (tests.sofa.test_runner, tests.sofa.test_implement) show the same placeholder shape, so the cause predates this change.
suggested fix: File its own item on the runner's inventory collection: collect (or recollect after the implement commit) in the executed suite's environment, repo root with src on the path, so module rows resolve to cases instead of unittest.loader._FailedTest placeholders.
