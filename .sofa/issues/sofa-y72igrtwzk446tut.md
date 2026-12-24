---
schema: 1
id: sofa-y72igrtwzk446tut
title: Define the ledger's dependency on externally created tables
type: chore
created: '2026-12-24T06:10:56Z'
author: sofa
source: null
external_ref: sofa:quality-review:fb293bad5da4fe3da06dc5dba02c785e
links:
- type: duplicates
  target: sofa-u3ziftrgz7lfqumt
attachments: []
---

Work class: refactoring
Quality review: daily · review-state-resources · component ledger · component level
Location: src/diwan/__init__.py:Ledger.active_event / Ledger.admit / Ledger.settle / report
Observed: Ledger methods issue SQL against tables absent from its own schema with inconsistent presence checks.
Expected: All tables the ledger reads or writes are either owned and created by it or reached through an explicit interface whose absence is handled uniformly.
Evidence: active_event and admit query/update `recovery_ops`; report probes sqlite_master for 'deliveries', 'holds', 'recovery_ops' and joins check_attempts; Ledger.create creates only pool, runs, requests, corrections and events.
Suggested change: Inventory every table referenced in diwan/__init__.py, decide ownership per table, add missing DDL or a declared interface module, and route optional-table reads through one helper.
Impact: high · Effort: m · Confidence: high
Check/sensor: Test opening a ledger created by Ledger.create and exercising active_event/admit/settle/report; assert no missing-table error and that every optional-table access goes through the same presence guard.
Affected paths: src/diwan/__init__.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The ledger reads and writes recovery_ops, deliveries, holds and check_attempts, and probes for them in sqlite_master, but Ledger.create creates none of them. Its correctness therefore depends on schema owned by another component with no declared interface; on a ledger without recovery_ops, admit's `UPDATE recovery_ops ...` can fail or silently do nothing depending on the guard. Either create the tables here, declare their owning module and interface, or guard every access consistently.
Finding key: ledger-foreign-tables
