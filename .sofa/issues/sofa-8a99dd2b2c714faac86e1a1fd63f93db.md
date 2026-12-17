---
schema: 1
id: sofa-8a99dd2b2c714faac86e1a1fd63f93db
title: Add pre-replace failure sensor and its guard for _atomic_write_bytes temp unlink
type: task
created: '2026-12-15T06:34:33Z'
author: sofa
source: null
external_ref: sofa:task:sofa-8a99dd2b2c714faac86e1a1fd63f93db
links:
- type: parent-child
  target: sofa-tzjxj3koe5bvfb2b
attachments: []
---

Add one sensor for the temp-unlink-on-error branch; no src change.
- tests/ottoman/test_store.py:3-9 add `import errno` and `from unittest import mock`.
- tests/ottoman/test_store.py:114-117 area add TrackerTests.test_a_write_that_fails_before_replace_leaves_no_temporary_file: with mock.patch("ottoman.store.os.replace", side_effect=OSError(errno.ENOSPC, "no space")) assertRaises(OSError, self.tracker.create, title="t", body="b"); then assertEqual([], list(self.tracker.issues.glob("*.tmp"))) and assertEqual([], self.tracker.list()); assertRaises(IssueError, self.tracker.get, iid) for the attempted id if captured.
- Declare one executable guard {criterion: c1, case: '<module>.TrackerTests.test_a_write_that_fails_before_replace_leaves_no_temporary_file', mutation: {path: 'src/ottoman/store.py', old: verbatim store.py:70-76 except block, new: '    except BaseException:\n        raise'}}.
- Must hold: branch src/ottoman/store.py:67-75 unchanged; existing success-path guard test_store.py:114-117 green; guard proof=pass (c2).
- Do not edit src/ottoman/store.py; do not touch other tracker paths.
