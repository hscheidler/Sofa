---
schema: 1
id: sofa-ynpsxabtg2kjkdj4
title: Make the report reader's read-only path explicit and non-mutating at the filesystem
  level
type: chore
created: '2026-12-24T06:44:55Z'
author: sofa
source: null
external_ref: sofa:quality-review:56187702f170e2aa43171fc62e32e4b1
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-memory-concurrency · component ledger · class level
Location: src/diwan/__init__.py:report / Ledger.connection
Observed: Read-only behaviour is a caller convention verified by tests, not a ledger-level read-only connection contract.
Expected: A ledger-provided read-only connection (mode=ro, no DDL, explicit refusal when the file is missing/corrupt) is the only path used by reporting reads.
Evidence: test_report_tableless_ledger.py comments 'probe reads, never writes' and asserts `path.read_bytes()` unchanged after `report._ledger`; test_report_corrupt_ledger.py asserts the same for corrupt bytes. The architecture observations record `report()` probing sqlite_master for 'deliveries', 'holds', 'recovery_ops' and joining `json_extract(pin,'$.delivery_key')`, and the ledger's only connection helper is the read-write `Ledger.connection()`.
Suggested change: Add `Ledger.readonly()` (or a module-level `read_only_connection(path)`) that opens with `file:...?mode=ro` URI, applies a short timeout, and refuses missing files; route report() and recent_runs through it.
Impact: medium · Effort: s · Confidence: medium
Check/sensor: A test that patches or removes the write path and asserts report() uses the read-only helper, plus an existing byte-unchanged assertion kept green.
Affected paths: src/diwan/__init__.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

`report()` and the module-level readers open the ledger by path and rely on sqlite3's read-only URI/`mode=ro` convention documented in tests; the ledger itself has no read-only open helper, so the safety property that a reporting read cannot create, migrate or WAL-checkpoint the file is asserted only in tests (test_report_tableless_ledger.py asserts bytes unchanged) rather than enforced in one place. `report()` also probes sqlite_master for tables owned by other components (deliveries, holds, recovery_ops, check_attempts) and joins json_extract(pin,'$.delivery_key'), so a report read touches attacker-controlled pin JSON and foreign tables. Give the ledger an explicit read-only connection entry point that refuses to open non-existent or unreachable files, cannot run DDL, and is the single path used by report(), so the no-write property is structural rather than test-pinned.
Finding key: ledger-readonly-open-contract
