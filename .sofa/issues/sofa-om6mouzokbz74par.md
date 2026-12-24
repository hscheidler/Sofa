---
schema: 1
id: sofa-om6mouzokbz74par
title: Bound the schema/corruption probing cost and make report reads cheap on a corrupt
  or half-formed ledger
type: chore
created: '2026-12-24T06:37:13Z'
author: sofa
source: null
external_ref: sofa:quality-review:2237990195e9b3cbdf98a6a392ddba09
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-performance · component ledger · function level
Location: src/diwan/__init__.py:report
Observed: Schema introspection (sqlite_master lookups plus PRAGMA table_info) runs inline inside report() on every report build with no consolidation.
Expected: A single, named schema-capability helper (optionally memoised per ledger path/schema version) used by report and recent_runs, so repeated report/dashboard polls do not repeat identical introspection queries.
Evidence: Architecture observation: report() probes sqlite_master for 'deliveries', 'holds', 'recovery_ops' and runs `columns = {row["name"] for row in db.execute("PRAGMA table_info(runs)")}` before building its column projection; the report tests (test_report_ledger_shape.py, test_report_ledger_column_contract.py) exercise these probe paths repeatedly.
Impact: low · Effort: m · Confidence: medium
Check/sensor: Instrument `sqlite3.Connection.execute` in a test that calls report.build twice on the same ledger and assert the probe query count does not double; plus `python -m unittest tests.sofa.test_report_ledger_shape tests.sofa.test_report_ledger_column_contract`.
Affected paths: src/diwan/__init__.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

report() and _ledger probe sqlite_master and PRAGMA table_info on every call, and recent_runs/tableless paths issue extra probes. On a corrupt ledger each probe raises and is caught per call, and the read-only report path re-opens the connection every time. Confirm the probe cost with a measurement (number of queries per report build) and consolidate the schema capability probe into one cached-per-path check in the ledger, so a dashboard/report poll does not repeat identical introspection queries.
Finding key: schema-probe-repeated-per-report
