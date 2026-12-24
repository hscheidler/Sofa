---
schema: 1
id: sofa-pzugitcg6cfc5hrp
title: Declare the cross-component schema contract for recovery_ops/deliveries/check_attempts
  instead of probing and writing them blindly
type: chore
created: '2026-12-24T06:06:51Z'
author: sofa
source: null
external_ref: sofa:quality-review:908451191f5a37d621b26dc32a121b93
links:
- type: duplicates
  target: sofa-etoynknchh6tjkwc
attachments: []
---

Work class: refactoring
Quality review: daily · review-component-design · component ledger · component level
Location: src/diwan/__init__.py:Ledger.admit / Ledger.settle / Ledger.active_event / report
Observed: Conditional presence checks plus unconditional UPDATE/SELECT against foreign tables; recovery state gates admission while admission mutates recovery progress, with no owned interface or migration order.
Expected: The ledger either owns these tables (creating/migrating them in Ledger.create/__init__) or calls a declared collaborator API; no raw SQL against another component's tables and no split ownership of the ledger file.
Evidence: Smells recorded: 'broken modularization' — active_event and admit read recovery_ops, report() probes sqlite_master for 'deliveries', 'holds', 'recovery_ops' and joins check_attempts and json_extract(pin,'$.delivery_key'), none of which Ledger.create creates; 'inappropriate intimacy' — recovery_ops exists only conditionally (`SELECT 1 FROM sqlite_master WHERE type='table' AND name='recovery_ops'` in active_event and report), yet admit and settle do `UPDATE recovery_ops SET progress=? WHERE id=?`; 'feature envy' on report() reconstructing recovery/check/delivery projections from raw SQL; additionally src/sofa/backup.py:_sweep executes `CREATE TABLE IF NOT EXISTS raw_copies(...)` inside the ledger transaction.
Suggested change: Move recovery_ops/deliveries/check_attempts/raw_copies DDL into the ledger's schema owner (or into those components' own ledger-attached migrations invoked explicitly at create/open), replace the sqlite_master probes with an explicit table-presence flag recorded at open, and have admit/settle/report call typed accessors rather than raw UPDATE/SELECT.
Impact: high · Effort: l · Confidence: high
Check/sensor: Unit test: construct a ledger via Ledger.create only, then admit/settle/active_event/report must not crash or no-op on foreign tables; a grep check that no `sqlite_master` table probe guards a write path.
Affected paths: src/diwan/__init__.py, src/sofa/backup.py, tests/diwan/test_ledger_prior_runs.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The ledger writes and reads tables it never creates (`recovery_ops`, `deliveries`, `check_attempts`) and probes `sqlite_master` to see whether they exist. Admission and settlement mutate recovery progress conditionally, so the ledger's correctness depends on schema owned by another component with no declared interface; a schema change there breaks or silently no-ops admission.
Finding key: ledger-foreign-schema-contract
