---
schema: 1
id: sofa-gmn5kfsdmc4tf6be
title: In project_config.write_json, os.fsync the temp file after close (and…
type: chore
created: '2026-12-15T18:31:20Z'
author: sofa
source: null
external_ref: sofa:review-finding:1ab6edbb6b7ee7884705efd5b1292d4edf667bb07638ab40bad3c0d9b7c02177
links:
- type: discovered-from
  target: sofa-130c3bbd63d2e198fe2ad68f85e32e7c
attachments: []
---

Independently found by the review of sofa-130c3bbd63d2e198fe2ad68f85e32e7c (pull request #248) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/project_config.py write_json (temp file written and replaced without fsync)
scenario: Power loss or kernel panic between write_json's temp-file write and the journaled rename reaching stable storage: deploy.json (or any written config) can be zero-length or the previous content after restart; the launcher reads deploy state.
expected: For an atomic write to be a commit point under crash, the temp file's data should reach stable storage before the rename (fsync the temp, and ideally the directory after replace), the way the project's own ottoman atomic write pins it (tests.ottoman.test_atomic_write_fsync).
observed: write_json closes and replaces with no fsync anywhere; this predates the change - the change only adds the mode parameter and one more consumer (deploy.json). A zero-length deploy.json degrades safely: read_json raises JSONDecodeError (ValueError), read_state catches it and returns {}, and the deploy decision uses the .revision marker, not deploy.json, so no stale install is ever claimed.
evidence: Supplied diff of write_json shows json.dump, f.close(), optional chmod, tmp.replace, no f.flush()/os.fsync; contrast tests.ottoman.test_atomic_write_fsync in the inventory.
suggested fix: In project_config.write_json, os.fsync the temp file after close (and optionally the parent directory after replace), matching ottoman's pinned atomic-write pattern; add a guard mirroring tests.ottoman.test_atomic_write_fsync.
