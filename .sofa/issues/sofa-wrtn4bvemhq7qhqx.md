---
schema: 1
id: sofa-wrtn4bvemhq7qhqx
title: In _read_only's consumers (or a shared open-and-check helper), catch…
type: chore
created: '2026-12-12T21:30:35Z'
author: sofa
source: null
external_ref: sofa:review-finding:4356f6f3974274ae3d7a2d48b1199baa9166d2a7d35ab5f8a6e91b68587f95c3
links:
- type: discovered-from
  target: sofa-f9abce446609fdca5de6a06ac7690e1c
attachments: []
---

Independently found by the review of sofa-f9abce446609fdca5de6a06ac7690e1c (pull request #65) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/report.py _read_only (~:97-103) consumed by _ledger (~:106) and recent_runs (~:140-158); identical pattern already at base dc2735b in _ledger:97-101
scenario: A caller (report build or the new dashboard recent_runs consumer) passes a ledger_path whose file exists but has no runs table - a zero-byte, truncated, or foreign-schema SQLite file, e.g. from an interrupted ledger creation.
expected: Degrade like the documented missing-ledger path: _ledger returns {} and recent_runs returns [] (or a named diagnostic), never an exception.
observed: path.is_file() passes, the mode=ro connection opens, and the first 'SELECT ... FROM runs' raises sqlite3.OperationalError('no such table: runs') out of the report/dashboard call.
evidence: base..head diff read: the only guard before querying is path.is_file(); no try/except wraps execute in either consumer; test_recent_runs_reads_ledger_read_only and the limit-edge case both create the runs table, so the table-less file is unguarded. _ledger at base dc2735b (visible in the diff context) has the identical shape, so the pattern predates main's new helpers; recent_runs' docstring promises only the missing-file case, which it meets. Static reading; not executed in this review.
suggested fix: In _read_only's consumers (or a shared open-and-check helper), catch sqlite3.OperationalError or verify the runs table via sqlite_master, and return the empty shape ({}/[]) exactly as for a missing file; add a guard case for a present-but-table-less ledger file.
