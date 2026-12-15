---
schema: 1
id: sofa-6tnj6gb5bgj2n3um
title: 'File a housekeeping item: re-run the three configured checks at the final…'
type: chore
created: '2026-12-15T16:55:40Z'
author: sofa
source: null
external_ref: sofa:review-finding:c257acc3ee03cd407232725e5e66de150a39f3f9511d422320bb769af20799f8
links:
- type: discovered-from
  target: sofa-a5049b6ec202196f07e5f0598684d0a1
attachments: []
---

Independently found by the review of sofa-a5049b6ec202196f07e5f0598684d0a1 (pull request #240) and filed rather than fixed there.

severity: trivial
attribution: pre-existing-unrelated
location: verification record (diagnostics head 76a3f8fa, unit-tests 1073/1073) vs head e383a6d4 diff tests/sofa/test_promote.py (+4 collected test methods, base count 1070)
scenario: A later reader reconciles the recorded verification evidence with the merged diff: base suite 1070 plus four added collected test methods should read 1074, the recorded head count is 1073, and the diagnostics name head 76a3f8fa while the review head is e383a6d4 and guard scratch runs cite aa302b84.
expected: Recorded check counts and head identifiers match the reviewed head so the 'all added cases collected and green' inference is directly checkable.
observed: Count delta +3 is stated as 'the 3 added methods' although the cumulative diff adds four methods; the diagnostics head hash differs from the review head, so the recorded suite count cannot be tied to the reviewed tree.
evidence: Supplied diff (four `def test_` additions in MergeConflictTests); verification diagnostics 'unit-tests: 1073/1073 (head 76a3f8fa)' vs task head e383a6d4; guard scratch runs cited at aa302b84. The park, resolver and meta-guard cases are independently proven to run and bite by the runner-executed mutation proofs, so the substantive coverage claim holds regardless.
suggested fix: File a housekeeping item: re-run the three configured checks at the final review head and record the count and head hash from the same snapshot, so recorded suite counts always reconcile with the diff's added collected cases.
