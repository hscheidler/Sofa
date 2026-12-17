---
schema: 1
id: sofa-54usaa6kwyhr7jg7
title: 'File as its own work item on the test-evidence pipeline: re-collect the…'
type: chore
created: '2026-12-15T07:51:45Z'
author: sofa
source: null
external_ref: sofa:review-finding:f144c1f42d53aec2cd7184dec9b488dcf49cc8aa7e58822f7e9efb012a807913
links:
- type: discovered-from
  target: sofa-f7e9b2ab802d64b9a53a2c4100114dc7
- type: duplicates
  target: sofa-j6cd6cvc3o7lxtpl
attachments: []
---

Independently found by the review of sofa-f7e9b2ab802d64b9a53a2c4100114dc7 (pull request #176) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: supplied test_inventory artifact (unittest.loader._FailedTest.tests.* entries, including all other tests.sofa.test_controller_* modules and tests.sofa.test_runner) vs the recorded unit-tests check (887 passed, 0 failures, exit 0)
scenario: A reviewer, verifier or guard trusts the suite-green record or the inventory for the controller's surrounding regression coverage; one of the two artifacts misdescribes what actually executed, so a claim like 'the controller's existing tests ran and passed' cannot be confirmed
expected: The test inventory and the executed suite record describe the same execution: every listed id corresponds to a case that ran, and no module that fails to import is counted as part of a green run
observed: New this round, not in the previous round's findings. The runner-supplied test inventory lists roughly 75 modules as unittest.loader._FailedTest import failures — including every other controller test module (concurrency, cursors, deferrals, ledger_gate, lifecycle, planner_blocker, retry, slot, tick) plus test_runner, test_implement, test_storage and the gateway/report/planning modules — while the recorded unit-tests check reports 887/887 passed with 0 failures and exit 0. A loader-failure case errors when run, so both artifacts cannot describe the same execution: either the inventory was collected in a different or degraded environment than the executed run (the verifier's own handover marks 'test inventory reflects the executed suite' as an assumption), or the 887/887 summary does not reflect the run the inventory describes. Which artifact is wrong could not be determined from the supplied evidence.
evidence: The supplied inventory's unittest.loader._FailedTest entries counted directly (~75); the executed check record reports counts {passed: 887, total: 887}, exit 0; C6's own baseline note records the broken sensor import; verifier handover records the inventory-to-run identity as assumed, not verified. The new guard case appears in the inventory as a real collected case and its mutation proof is pass, so the change's own executed evidence is independent of this discrepancy.
suggested fix: File as its own work item on the test-evidence pipeline: re-collect the inventory in the same invocation and environment as the executed suite run (or have the collector record its environment and revision alongside the ids) and reconcile the _FailedTest entries against the run summary; also fix the underlying broken sensor import so controller modules import in every environment. Does not hold this pull request: the change's own surface is executed and mutation-proven independently of this artifact.
