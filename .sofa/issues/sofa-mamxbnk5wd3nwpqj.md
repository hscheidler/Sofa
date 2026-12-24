---
schema: 1
id: sofa-mamxbnk5wd3nwpqj
title: Report readers' corrupt-ledger contract pins SQLite's build-dependent error
  text
type: chore
created: '2026-12-24T06:20:49Z'
author: sofa
source: null
external_ref: sofa:quality-review:4c1d403a9468c3fc4ba5c8ca36e1df7e
links:
- type: duplicates
  target: sofa-k2kj757xpo76tmme
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-contract · component ledger · component level
Location: tests/sofa/test_report_corrupt_ledger.py:CorruptLedgerTests.test_ledger_raises_on_corrupt_bytes
Observed: Exact equality on SQLite's error text and a hand-crafted corrupt header.
Expected: Assert the exception type (sqlite3.DatabaseError) and read-only behavior; do not depend on the exact message string beyond a coarse marker.
Evidence: `self.assertEqual(str(raised.exception), "file is not a database")` in two tests; module docstring records the header probe was build-specific ('Probe-confirmed on this build').
Suggested change: Replace the `assertEqual(str(exc), ...)` with a type assertion (already present) and a loose check such as `'database' in str(exc).lower()`, or drop the message check in favour of the bytes-unchanged assertion.
Impact: low · Effort: s · Confidence: medium
Check/sensor: tests/sofa/test_report_corrupt_ledger.py under a different SQLite build / `python -c 'import sqlite3; print(sqlite3.sqlite_version)'`
Affected paths: tests/sofa/test_report_corrupt_ledger.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The corrupt-ledger guards assert `str(raised.exception) == "file is not a database"` for both `report._ledger` and `report.recent_runs`, and the fixture is a hand-crafted header (`b"SQLite format 3\x00" + b"\xff"*84`) whose parse failure message depends on the SQLite build. That pins an implementation detail rather than the contract (the read raises `sqlite3.DatabaseError` and leaves the bytes unchanged). Asserting type plus a substring/behavior keeps the same guarantee and stops the test from breaking on a different SQLite version.
Finding key: corrupt-ledger-sensitive-equality
