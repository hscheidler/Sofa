---
schema: 1
id: sofa-27tvccxnqbdoycul
title: Make atomic state writes durable with fsync before rename
type: chore
created: '2026-12-23T10:34:48Z'
author: sofa
source: null
external_ref: sofa:quality-review:30a23fe629c385d5c52fa43e45860960
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-data-durability · component quality · class level
Location: src/sofa/quality.py:_atomic_write
Observed: Atomic rename prevents readers from seeing a partially written path, but the temp file contents and the directory entry are not forced to durable storage. A power loss or kernel crash after `_atomic_write` returns can leave components.json, latest.json, a heatmap snapshot or a report empty/stale even though the caller believed persistence succeeded.
Expected: State writes are flushed and fsynced before rename, and the parent directory is fsynced after rename, so a returned write survives a crash; temp files are still cleaned on failure.
Evidence: `_atomic_write` writes with `os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle: handle.write(text)` and then immediately calls `os.replace(tmp, path)`; there is no `handle.flush()`, no `os.fsync(handle.fileno())`, and no fsync of `path.parent` after the rename.
Suggested change: In `_atomic_write`, call `handle.flush()` and `os.fsync(handle.fileno())` before closing, perform `os.replace`, then open `path.parent` and fsync it on POSIX; keep the existing cleanup path for failures.
Impact: high · Effort: s · Confidence: high
Check/sensor: Add a unit test around `quality._atomic_write` that patches `os.fsync` and `os.replace` and asserts file fsync occurs before replace and parent-directory fsync after replace; use `strace -f -e fsync,rename` over a scan as runtime evidence.
Affected paths: src/sofa/quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

`_atomic_write` is the single persistence primitive for components.json, latest.json, heatmap snapshots, reports, scan status and review state. It provides atomic visibility via `os.replace` but does not force data or directory metadata to stable storage, so a crash after a successful write can lose or truncate durable state.
Finding key: quality-atomic-write-no-fsync
