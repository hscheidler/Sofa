---
schema: 1
id: sofa-k7jl6h5u3kynw4rh
title: File as its own work item (do not hold sofa-7ccdd0945885f2579e2b80fd47ca472f):…
type: chore
created: '2026-12-14T16:27:58Z'
author: sofa
source: null
external_ref: sofa:review-finding:8bee2ff519681bb5d45935ae1f119fdba54a8a6f56e5e1b3a9e11ee2d44bce1a
links:
- type: discovered-from
  target: sofa-7ccdd0945885f2579e2b80fd47ca472f
- type: blocks
  target: sofa-syeugqvykxtpmphl
- type: duplicates
  target: sofa-arcoq7lqqwvtksp6
attachments: []
---

Independently found by the review of sofa-7ccdd0945885f2579e2b80fd47ca472f (pull request #151) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/ottoman/store.py Tracker._write (sequential _atomic_write calls at store.py:130-131, unchanged by diff 72493183..be22ab2a)
scenario: A failure lands after the master file's os.replace but before the state file's _atomic_write completes: in head, a _fsync_dir OSError on the master write (the new post-rename abort point between the two writes), or on base a state-write failure or host interruption after the non-durable rename. Tracker._write aborts with the new master bytes on disk and state.json still carrying the previous master_sha256.
expected: After a failed tracker write the files on disk are mutually consistent: state.json's master_sha256 matches the master bytes on disk, or the mismatch is detected and surfaced as recoverable.
observed: The mixed state persists on disk until the next successful _write rewrites both files together. Readers parse the files without comparing master_sha256 to the master bytes (guard evidence for WriteOrderTests: 'readers never compare hashes'), so the stale hash is never detected; an operator inspecting state.json sees a hash that does not match the master bytes.
evidence: The diff touches only _atomic_write_bytes/_fsync_dir and tests/ottoman/test_atomic_write_fsync.py; _write is untouched. Head adds a post-rename abort point (directory fsync) between the two writes; base already had the window (rename without fsync, then a state-write failure), so the problem is reachable on both base and head and was not caused by this change.
suggested fix: File as its own work item (do not hold sofa-7ccdd0945885f2579e2b80fd47ca472f): either make the reader validate state.json's master_sha256 against the master bytes on disk and surface a mismatch as a recoverable error, or document that a failed update may leave state one write behind until the next successful _write.
