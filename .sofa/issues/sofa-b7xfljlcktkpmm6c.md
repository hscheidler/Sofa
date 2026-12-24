---
schema: 1
id: sofa-b7xfljlcktkpmm6c
title: Make report's corruption/error contract type-based instead of pinning SQLite
  text
type: chore
created: '2026-12-24T06:09:14Z'
author: sofa
source: null
external_ref: sofa:quality-review:984f457278ae7b386c60f9035bde1d37
links:
- type: duplicates
  target: sofa-mamxbnk5wd3nwpqj
attachments: []
---

Work class: refactoring
Quality review: daily · review-component-design · component ledger · component level
Location: tests/sofa/test_report_corrupt_ledger.py:CorruptLedgerTests and tests/sofa/test_report_ledger_shape_surface.py
Observed: Tests pin message text and rendered strings that belong to SQLite and the renderer, not to the ledger reader's contract, and several cases assert the same cluster with no discriminating check.
Expected: Tests assert exception type/semantics (sqlite3.DatabaseError raised, bytes unchanged, structured fields empty) and the dashboard's structured `ledger_error`, with rendering format covered by at most one case.
Evidence: Smells recorded: 'sensitive equality' — `self.assertEqual(str(raised.exception), "file is not a database")` asserted in both test_ledger_raises_on_corrupt_bytes and test_recent_runs_raises_on_corrupt_bytes; 'flaky test' — CORRUPT_BYTES is a hand-crafted header `b"SQLite format 3\x00" + b"\xff" * 84` relying on parser/build behaviour; 'sensitive equality' — assertions on rendered fragments "spend: 0.0" / "ledger unreadable" rather than structured ledger fields; 'duplicate assertion' — the same `spend==0.0, failed==0, retries==0` + marker absence cluster repeated across three cases; 'eager test' in test_c6/test_c7 combining two behaviours.
Suggested change: Relax exact-message equality to type + non-empty-message assertions, keep the byte-unchanged check, and collapse the repeated zero-figure cluster into one structured-field assertion with a single render-format case.
Impact: low · Effort: s · Confidence: medium
Check/sensor: Replace `assertEqual(str(exc), ...)` with `assertIsInstance(exc, sqlite3.DatabaseError)` plus a non-empty-message check, and re-run tests/sofa/test_report_corrupt_ledger.py and test_report_ledger_shape_surface.py on the target SQLite build.
Affected paths: tests/sofa/test_report_corrupt_ledger.py, tests/sofa/test_report_ledger_shape_surface.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Corrupt-ledger tests assert the exact SQLite message and hand-crafted corrupt bytes, and rendered-output fragments, which couples the ledger's read-only error contract to a specific SQLite build and report format. Refactoring the reader or upgrading SQLite would break tests for reasons unrelated to the contract.
Finding key: ledger-corrupt-contract-tests
