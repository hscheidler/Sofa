---
schema: 1
id: sofa-f5vxia6iizzuggg2
title: 'File as its own runner-tooling item, not part of this pull request: collect
  the…'
type: chore
created: '2026-12-15T13:02:39Z'
author: sofa
source: null
external_ref: sofa:review-finding:7bf4c313d853976385bae6260f2a2324162ad43df82f5b9b3500d9fa62a31824
links:
- type: discovered-from
  target: sofa-c31f6cc0c994fc62d0c21e6bc59bde16
- type: duplicates
  target: sofa-cuam2cb7r2zmde42
attachments: []
---

Independently found by the review of sofa-c31f6cc0c994fc62d0c21e6bc59bde16 (pull request #205) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: runner test-inventory collection step (collector source outside the supplied scope); observed in the test_inventory input for sofa-c31f6cc0c994fc62d0c21e6bc59bde16
scenario: A verifier or reviewer maps a criterion to case-level evidence using the supplied test inventory: tests.sofa.test_promote and many modules that pass in the executed suite are listed only as unittest.loader._FailedTest placeholders, so the new guard case has no case-level inventory entry.
expected: Inventory collected with the same command and environment as the executed suite, so modules that collect and pass there appear with their case names (here: tests.sofa.test_promote.SequentialFanoutGuardTests.test_8_perspectives_run_at_most_one_verifier_turn_in_flight).
observed: The inventory lists tests.sofa.test_promote (plus e.g. tests.sofa.test_runner, tests.ottoman.test_store, and dozens more) as unittest.loader._FailedTest entries, while the executed run at head passes 927/927 with exit 0 — the two artifacts describe different collection contexts.
evidence: Supplied test_inventory compared against the supplied unit-tests check result (927/927, exit 0) at head 116f28b; the same contradiction holds against the baseline 926/926. The suite-integrity discovery guards (tests.sofa.test_suite_integrity) pass, so repository discovery itself is intact; the mismatch is in the collection context, not the tests.
suggested fix: File as its own runner-tooling item, not part of this pull request: collect the test inventory with the same command and environment as the executed suite run (PYTHONPATH=src python -m unittest discover -s tests -t . -p 'test_*.py' at the reviewed revision) so inventory entries and executed cases correspond.
