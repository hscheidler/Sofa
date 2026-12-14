---
schema: 1
id: sofa-rfllymf7vvyjsagt
title: File an item to refresh guard declarations against head before proving (or…
type: chore
created: '2026-12-13T06:35:06Z'
author: sofa
source: null
external_ref: sofa:review-finding:4e31c7144b873c8e0a3c37370e8f533604c81624c63e0608c13635350d8c32a2
links:
- type: discovered-from
  target: sofa-e796460b9adb1da65eb9f47211cc2bc2
- type: blocks
  target: sofa-53js5zutakfzre6s
attachments: []
---

Independently found by the review of sofa-e796460b9adb1da65eb9f47211cc2bc2 (pull request #80) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: Guards array for C1/C2 (cases PermittedFilesTests.test_the_protect_tests_contract_states_the_permitted_set and .test_protect_tests_context_carries_permitted_files, path tests/sofa/test_implement.py) vs head src/sofa/delivery.py protect-tests contract sentence and src/sofa/implement.py:827-831; the exact-string declaration mechanism lives in the pre-existing protect-step/guard-proof pipeline, not in this diff
scenario: The protect step declares a new guard's mutation with an exact-string preimage for code it has not seen; the implement step writes the promised behavior with different wording (C1's contract sentence) or different line-wrapping (C2's assignment), so the declared old string matches nothing at head and the mutation proof is skipped as stale.
expected: A declared guard mutation's old string matches the merged head exactly once, so the proof executes and each new sensor's live-ness is demonstrated by execution rather than assumed.
observed: C1's declared old sentence 'The permitted files are the sorted declared touchpoints plus a new tests/ file.' does not exist at head (head writes 'the permitted set is the task's declared touchpoints plus the new-test allowance, so a guard's path must lie inside it.'); C2's declared single-line assignment is wrapped across two lines at head; guard_proofs contains records only for C4/C5, so both new guards ship without executed proofs.
evidence: guards[0].mutation.old and guards[1].mutation.old against the delivery.py and implement.py hunks in the diff; guard_proofs limited to C4/C5; verify handover records 'stale pending-guard declaration, skipped' for both; sensors verified live statically (red-at-base by construction; both declared near-misses flip their cases).
suggested fix: File an item to refresh guard declarations against head before proving (or declare wording-robust needles): redeclare C1's mutation against the actual head sentence and C2's against the wrapped assignment dropping | {"tests/"}, then execute both proofs; while refreshing C1, strengthen the case from the bare word 'permitted' to a content needle (declared touchpoints plus new-test allowance), since the current assertion passes for any sentence containing 'permitted'.
