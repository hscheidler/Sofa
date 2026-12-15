---
schema: 1
id: sofa-tzjxj3koe5bvfb2b
title: 'File as its own work item: add a case to tests/ottoman/test_store.py or the…'
type: chore
created: '2026-12-14T16:27:53Z'
author: sofa
source: null
external_ref: sofa:review-finding:8888f3bc5052a5e26347e69b231b7f4c832a034667790f0ad9c7b71fac698ea3
links:
- type: discovered-from
  target: sofa-7ccdd0945885f2579e2b80fd47ca472f
attachments: []
---

Independently found by the review of sofa-7ccdd0945885f2579e2b80fd47ca472f (pull request #151) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/ottoman/store.py _atomic_write_bytes except path (unlink temp on BaseException); present at base 72493183, unchanged by this diff
scenario: A write fails before os.replace (ENOSPC, EIO, or a fsync error on the temp fd); the except path must unlink the sibling temp and re-raise. A later edit removing or weakening the unlink leaves .tmp litter in the issues directory on every failed write.
expected: A test fails if the temp-unlink-on-error cleanup is removed or weakened.
observed: No test injects a pre-replace failure. The existing no-temp guard and mutation D cover only the replace-skipped success path; the except-unlink path itself runs in no current case. The gap exists at base 72493183, so this change did not cause it and it must not hold this pull request.
evidence: tests/ottoman/test_store.py and the new guard file contain no case that makes stream.write, flush, or fsync raise before replace; guard_proofs list no mutation targeting the except path. Base store.py already carries the same try/except unlink.
suggested fix: File as its own work item: add a case to tests/ottoman/test_store.py or the guard file that patches os.fsync (or stream.write) to raise before os.replace and asserts that no *.tmp file remains in the directory and that OSError propagates to the caller.
