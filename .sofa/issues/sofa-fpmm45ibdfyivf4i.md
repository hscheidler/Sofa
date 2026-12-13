---
schema: 1
id: sofa-fpmm45ibdfyivf4i
title: 'File as its own work item, never part of this pull request: have the runner…'
type: chore
created: '2026-12-13T06:35:07Z'
author: sofa
source: null
external_ref: sofa:review-finding:e5831fa41eef5c579fbf6050687d98230c457c47d76f916c20ad7bdd35ab6f87
links:
- type: discovered-from
  target: sofa-e796460b9adb1da65eb9f47211cc2bc2
- type: duplicates
  target: sofa-rfllymf7vvyjsagt
attachments: []
---

Independently found by the review of sofa-e796460b9adb1da65eb9f47211cc2bc2 (pull request #80) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: guard records for C1 (src/sofa/delivery.py protect-tests text) and C2 (src/sofa/implement.py:827-831); sensors in tests/sofa/test_implement.py:654-693
scenario: The guard pipeline carries pre-declared mutation preimages as exact strings created before implementation. When the delivered code text differs from the declaration (line wrap in implement.py, reworded sentence in delivery.py), the runner cannot apply the mutation and skips the proof, leaving two of four guards on this task without executed evidence on the run record.
expected: Every declared guard's mutation proof executes against head, or the skip is recorded with an adjudicated reason and an equivalent sensor check performed some other way.
observed: guard_proofs contains executed proofs only for C4 and C5 (both pass). C1 and C2 proofs are absent; verify-done adjudicated them as stale skips because the declared preimages are absent from head bytes. Direct reading shows both tests still detect their declared wrong_changes, so the sensors are real even though the recorded mutations are inapplicable.
evidence: guards[].mutation strings for C1/C2 compared against supplied head src/sofa/delivery.py protect-tests text and src/sofa/implement.py:827-831 (wrapped across two lines); guard_proofs lists only C4/C5 with proof=pass; runner checks 543/543 exit 0; verify-done handover documents the stale-skip adjudication.
suggested fix: File as its own work item, never part of this pull request: have the runner re-derive or refresh pending-guard mutation preimages from head text before executing proofs, or record an adjudicated skip that pairs each skipped guard with an equivalent by-inspection sensor check, so C1/C2-class guards get executed evidence. The check to record: preimage match attempt against head bytes, plus the fallback sensor verification.
