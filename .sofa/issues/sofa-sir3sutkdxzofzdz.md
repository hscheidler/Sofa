---
schema: 1
id: sofa-sir3sutkdxzofzdz
title: 'File as its own work item: run the per-module test files for the loader-failed…'
type: chore
created: '2026-12-15T08:59:13Z'
author: sofa
source: null
external_ref: sofa:review-finding:efa8e5ee57711218d76a286183cff9cb3e72f1fa9093c69a48a4e4c619e8732e
links:
- type: discovered-from
  target: sofa-115d64400a5dd9e97c7e6251ea638b3c
attachments: []
---

Independently found by the review of sofa-115d64400a5dd9e97c7e6251ea638b3c (pull request #116) and filed rather than fixed there.

severity: unknown
attribution: pre-existing-unrelated
location: tests.sofa.test_implement and the other unittest.loader._FailedTest entries in test_inventory (collection-context import failures, including the module the diff's new test imports from, sofa.implement)
scenario: The executed evidence for this branch is the discover-pattern suite; the test inventory shows many core modules (tests.sofa.test_implement, test_planning, test_gateway_*, test_controller_*, tests.ottoman.test_store, others) failing to load where the inventory was gathered, so their per-module coverage is not part of the executed run that gates this merge.
expected: The real per-module tests for implement, planning, gateway, controller and the other loader-failed modules pass against head so the branch does not regress the flows the conflict resolver touches (implement corrections, planning helpers, gateway fetch paths).
observed: Not caused by this change: the inventory's loader failures predate the branch (verification.handover judged them a collector artifact; the executed discover run is green). What the change does add is a new cross-module import at test level (from diwan import Refused; import sofa.implement in PullRequestLookupTests) while the branch simultaneously touches promote.py's interactions with planning/implement flows; the per-module suites that would catch a regression there are not part of the executed evidence.
evidence: Base sources f09bf8b5 (verification.criteria baseline; verification could_not_check explicitly scopes this out: 'branch diff beyond the two task files ... no criteria supplied for it, not scored'); inventory listing tests.sofa.test_implement and the other _FailedTest entries; head test additions read.
suggested fix: File as its own work item: run the per-module test files for the loader-failed modules against head (and base for comparison) outside the discover run, so the branch's touch on their imports (test file now imports diwan.Refused, sofa.implement.local_json) is verified beyond the executed suite.
