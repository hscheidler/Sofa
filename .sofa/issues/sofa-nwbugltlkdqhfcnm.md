---
schema: 1
id: sofa-nwbugltlkdqhfcnm
title: Report readers accept any filesystem path and degrade silent write-free reads
  into an operational surface without path/identity checks
type: chore
created: '2026-12-24T06:42:34Z'
author: sofa
source: null
external_ref: sofa:quality-review:771a81bf660e1dfc286be726ce7abef0
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-access-control · component ledger · component level
Location: tests/sofa/test_report_corrupt_ledger.py:CorruptLedgerTests
Observed: The report readers treat any supplied path as an authorized ledger, so a caller passing the wrong file gets read-only parsing of foreign SQLite content instead of an explicit refusal; error text and schema probes are the only signal.
Expected: Reporting should validate the path against the project's configured ledger location (or accept a resolved Ledger handle), fail closed on unexpected paths/ownership, and negative tests should cover the refusal instead of relying on missing-file emptiness.
Evidence: `report._ledger(absent)` and `report.recent_runs(absent, 5)` are asserted to succeed on missing paths; corrupt bytes are accepted by path with no ownership/permission check. `test_report_ledger_shape.py`, `test_report_foreign_ledger_gate.py`, `test_report_tableless_ledger.py` all create arbitrary temp files and pass them in. No test checks that the report refuses a path outside the project or a path whose realpath differs.
Suggested change: Require the report entry points to take the project root or resolved ledger path from `ledger_path(repo)` and reject paths outside it; add a negative test for a foreign path and replace exact SQLite message assertions with type/contract assertions.
Impact: low · Effort: s · Confidence: low
Check/sensor: Add a test asserting `report._ledger(outside_path)` raises/returns a refusal when the path is not the project's ledger, and assert the filename/metadata checks; run `python -m unittest tests.sofa.test_report_corrupt_ledger tests.sofa.test_report_tableless_ledger`.
Affected paths: src/diwan/__init__.py, src/sofa/report.py, tests/sofa/test_report_corrupt_ledger.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The reporting path (`diwan.report`, `sofa.report._ledger`, `sofa.dashboard`) opens whatever path it is given with `sqlite3.connect(uri, uri=True)` / `mode=ro`. The protected tests pin that a corrupt or table-less file degrades to `{}` or raises `sqlite3.DatabaseError`, and that a missing file is empty. However, the report reader has no notion of the project's expected ledger path, no check that the path is the ledger it thinks it is (e.g. same file as `ledger_path(repo)`), and the `?mode=ro` URI does not block opening a path with a symlink or an attacker-chosen file name. For a read-only operator surface this is mild, but the tests themselves rely on exact SQLite error text and on the reader opening arbitrary temp files; a caller that passes a wrong path (a user-writable file, a network path) gets it opened and parsed rather than being refused. The negative evidence for access control is the absence of a test that the report refuses a ledger path outside the configured project root or an unexpected owner.
Finding key: report-reader-unvalidated-ledger-path
