---
schema: 1
id: sofa-jyvvbaxgsde6nqca
title: 'New work item: teach reconcile() to compare the state''s master_sha256 against…'
type: chore
created: '2026-12-13T11:40:24Z'
author: sofa
source: null
external_ref: sofa:review-finding:8f0ccafbf592abd7db0d15bc58e6a71f4ad71ea1afb20eec42b9c715e0213daf
links:
- type: discovered-from
  target: sofa-666403d64b43e6c993e2b6f5c66c2230
- type: duplicates
  target: sofa-arcoq7lqqwvtksp6
attachments: []
---

Independently found by the review of sofa-666403d64b43e6c993e2b6f5c66c2230 (pull request #91) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/ottoman/store.py _write two-write sequence (master then state), present identically at base c7e2e3e8
scenario: The process dies after os.replace of the master file and before os.replace of the state file; readers of the record then get new master content with the previous state until the next successful write. The same sequence also loses the history line if the append fails after both writes.
expected: A detection or repair path should flag the torn pair — this is the foreign-write design that recording the hashes starts.
observed: Base had the same window with no detection; head adds the hashes that would enable detection but no consumer compares them, so a torn pair still serves inconsistent data silently. Behavior and window width are unchanged from base; this change neither caused nor widened it.
evidence: Diff vs base shows write order and partial-failure behavior unchanged; reconcile has no hash comparison (see the comment finding); no criterion in this task covers crash-between-writes, and the verify handover marks hash consumption as later work.
suggested fix: New work item: teach reconcile() to compare the state's master_sha256 against the current master bytes (and history state_sha256 against the state file), reporting mismatches; this change deliberately only records the hashes.
