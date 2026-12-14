---
schema: 1
id: sofa-spcrepkntj2bdbhm
title: 'File as its own work item, never part of this pull request: fsync the temp
  file…'
type: chore
created: '2026-12-13T11:40:28Z'
author: sofa
source: null
external_ref: sofa:review-finding:72205d2aea9ae43bfc1a893fc39961f1e1ba01ae05787003f17a2066bc60b3b5
links:
- type: discovered-from
  target: sofa-666403d64b43e6c993e2b6f5c66c2230
- type: duplicates
  target: sofa-vf5nmg5yvlqluwwp
attachments: []
---

Independently found by the review of sofa-666403d64b43e6c993e2b6f5c66c2230 (pull request #91) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/ottoman/store.py _atomic_write_bytes, head approx :59-74 (same semantics as base _atomic_write)
scenario: Power loss or host crash in the window between the temp-file write and os.replace durability; on filesystems that reorder data blocks behind metadata the renamed master/state file can hold partial or empty content while the recorded hashes reference bytes that never persisted.
expected: Either the temp file is fsync'd before os.replace (and the directory after), or the store documents the accepted last-write loss window as part of its durability contract.
observed: No fsync of the temp file or the containing directory anywhere in the write path; rename is atomic but content durability is not forced.
evidence: Direct read of _atomic_write_bytes in the head diff (mkstemp, write, os.replace, no fsync); the gap exists identically at base c7e2e3e8 under the old name; this change only switched text to bytes and did not cause it.
suggested fix: File as its own work item, never part of this pull request: fsync the temp file before os.replace (and the directory after) in _atomic_write_bytes, or record the accepted power-loss window in the store's durability contract.
