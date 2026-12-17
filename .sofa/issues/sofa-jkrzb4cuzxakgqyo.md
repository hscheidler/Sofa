---
schema: 1
id: sofa-jkrzb4cuzxakgqyo
title: 'File as its own work item: extend the park case (or add a sibling) with value…'
type: chore
created: '2026-12-15T16:32:37Z'
author: sofa
source: null
external_ref: sofa:review-finding:b41908d9a296a68634c45cbe3ce39b5121350a77f0d7e18f86130629c01280d7
links:
- type: discovered-from
  target: sofa-a5049b6ec202196f07e5f0598684d0a1
attachments: []
---

Independently found by the review of sofa-a5049b6ec202196f07e5f0598684d0a1 (pull request #240) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: tests/sofa/test_promote.py::MergeConflictTests::test_park_rewrite_keeps_the_exact_record_key_set (writer under test: park spread in src/sofa/promote.py merge, CONFLICT_ROUNDS cap branch)
scenario: A future edit rewrites the park spread to keep all five record keys but clobbers base/ours/theirs values (e.g. base set to None or a stale value); the new key-set guard and the resolver hand-off case both stay green.
expected: The parked merge_conflict record preserves the seeded values BASE0/OURS0/THEIRS0 so the resolver turn reconciles from the recorded three-way inputs.
observed: The new c2 case asserts the exact key set, round==2 and paths values but never compares base/ours/theirs to the seeded values; c3 ties context values to whatever the record holds, so a clobbered record passes there too; no supplied case reads those values from the spread record.
evidence: Diff read: c2 assertions are set(mc)==CONFLICT_RECORD_KEYS, mc['round']==2, mc['paths']==['src/sofa/x.py'], park_reason contains 'merge conflict'. The c2 guard proof states the surviving cap test reads only round and park_reason. This gap exists at base (no key-set or value guard before T1) and is not caused or widened by this change; c2's criterion scopes the guard to key sets, so it is not a defect of this pull request.
suggested fix: File as its own work item: extend the park case (or add a sibling) with value assertions assertEqual(mc['base'], 'BASE0'), assertEqual(mc['ours'], 'OURS0'), assertEqual(mc['theirs'], 'THEIRS0') so a keys-intact values-clobbering spread goes red.
