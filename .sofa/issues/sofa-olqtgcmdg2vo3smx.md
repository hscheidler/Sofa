---
schema: 1
id: sofa-olqtgcmdg2vo3smx
title: 'File its own runner work item (never part of this pull request): capture the…'
type: chore
created: '2026-12-14T12:16:32Z'
author: sofa
source: null
external_ref: sofa:review-finding:c93e3031082f792b901c59e4cd00bf2df0de0552cfe3bc07f5f7e424b5c1f5ba
links:
- type: discovered-from
  target: sofa-e796460b9adb1da65eb9f47211cc2bc2
- type: duplicates
  target: sofa-5r2ergzivpubhjc6
attachments: []
---

Independently found by the review of sofa-e796460b9adb1da65eb9f47211cc2bc2 and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: runner test inventory supplied to this review, entries such as unittest.loader._FailedTest.tests.sofa.test_implement (also tests.sofa.test_controller_*, tests.sofa.test_delivery and roughly twenty other listed modules)
scenario: A reviewer or verifier reads the test inventory to judge import health or collection coverage and sees modules that the executed suite collects, runs and mutation-proves listed as unittest.loader._FailedTest placeholders.
expected: The inventory lists the same module set the executed discovery collects, so a _FailedTest entry exists only for a module that genuinely fails to import in the capture environment.
observed: tests.sofa.test_implement appears as unittest.loader._FailedTest while the same input shows that module collected and green (unit-tests 546/546 including its new cases) and its cases executed under mutation (guard_proofs C4/C5, detail 'the guard case failed under the mutation', which requires a real import and run). The inventory capture context therefore differs from the check execution context.
evidence: test_inventory row 'unittest.loader._FailedTest.tests.sofa.test_implement' versus checks name=unit-tests counts passed=546 total=546 exit 0, and guard_proofs cases tests.sofa.test_implement.GuardPendingTests.test_guards_are_deduped_by_case_keeping_the_first and test_only_the_added_guards_own_failures_are_a_pending_guard with proof=pass.
suggested fix: File its own runner work item (never part of this pull request): capture the test inventory in the same environment and PYTHONPATH as the executed unit-test check, or record the capture command with the inventory, so _FailedTest entries are actionable import failures rather than context artifacts. Check: re-capture the inventory next to a green 546/546 run and confirm tests.sofa.test_implement resolves to real cases.
