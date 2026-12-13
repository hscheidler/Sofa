---
schema: 1
id: sofa-bhvvq2ebwyu426mc
title: Run the inventory collector in the same environment as the unit-tests check;
  if…
type: chore
created: '2026-12-12T21:30:36Z'
author: sofa
source: null
external_ref: sofa:review-finding:44ee1ac1491fd1e42bf7ec6a7a2a7e970932ba82cf68c98865aa258d3cf37643
links:
- type: discovered-from
  target: sofa-f9abce446609fdca5de6a06ac7690e1c
- type: duplicates
  target: sofa-cuam2cb7r2zmde42
attachments: []
---

Independently found by the review of sofa-f9abce446609fdca5de6a06ac7690e1c (pull request #65) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: process runner test inventory collection (affects the inventory supplied with this task: ~38 modules listed as unittest.loader._FailedTest, incl. tests.sofa.test_runner, tests.sofa.test_shortlist_guards, tests.sofa.test_implement, tests.sofa.test_report)
scenario: A reviewer or classifier reads the supplied test inventory for a revision whose suite ran green and trusts its module membership and case names to scope evidence.
expected: The inventory lists exactly the modules and cases the executed unittest run collects (here 464/464 across the repository's test modules).
observed: The inventory marks ~38 modules as unittest.loader._FailedTest import failures, including modules whose cases demonstrably ran: the runner's unit-tests check reports 464/464 passed exit 0, and the executed guard_proofs ran named cases from tests.sofa.test_shortlist_guards and tests.sofa.test_runner. The two records cannot describe the same environment.
evidence: Supplied test_inventory vs runner check unit-tests {passed:464,total:464} exit 0 at head 6f4baea6; a genuine import failure inside the suite environment would have errored the run, so the suite side is confirmed executed and the inventory side is a collection artifact.
suggested fix: Run the inventory collector in the same environment as the unit-tests check; if loader failures persist there, fix the collector's import path. Until then consumers must treat inventory membership as unreliable and rely on executed suite counts and guard_proofs. Filed as its own runner/operations item; it does not hold this pull request.
