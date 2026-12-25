---
schema: 1
id: sofa-vn254d6dqlqomxbb
title: Pin the recovery_ops / external-table coupling with tests or declare the interface
type: chore
created: '2026-12-24T06:26:54Z'
author: sofa
source: null
external_ref: sofa:quality-review:89f702a9714e559b22fc0608d885db03
links:
- type: duplicates
  target: sofa-u3ziftrgz7lfqumt
attachments: []
---

Work class: refactoring
Quality review: daily · review-test-evidence · component ledger · component level
Location: src/diwan/__init__.py:Ledger.admit
Observed: No test in scope exercises admit/settle against a schema without recovery_ops, so the guard (or lack of one) that keeps the ledger usable standalone is unpinned.
Expected: A test that runs the core ledger lifecycle (create -> admit -> begin_request -> settle -> retire) on a bare Ledger.create database must pass; and the dependency on recovery_ops should be an explicit, documented seam (a narrow accessor or declared table contract).
Evidence: smell observation: 'The ledger queries tables it never creates: active_event and admit read recovery_ops … Ledger.create creates none of recovery_ops, deliveries, check_attempts.' In-scope fixtures (test_ledger_wedge_sweep.py:fresh_ledger -> Ledger.create) never create recovery_ops, yet the wedge tests call admit/begin_request/settle without error; whether admit's recovery_ops update is guarded (sqlite_master probe, as in active_event/report) is unverified.
Suggested change: Add a standalone-schema lifecycle test and extract the recovery_ops/deliveries reads behind named helpers (or table-existence guards with a single constant) so the cross-component schema contract is declared and tested.
Impact: high · Effort: m · Confidence: medium
Check/sensor: unittest tests/diwan/test_ledger_standalone_schema.py
Affected paths: src/diwan/__init__.py, tests/diwan/
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The ledger reads and writes tables it never creates (recovery_ops, deliveries, check_attempts). That cross-component schema dependency is asserted only indirectly. If admit's UPDATE recovery_ops SET progress=? runs on a ledger created by Ledger.create (no recovery_ops table), it would raise OperationalError; no test shows the intended behaviour.
Finding key: ledger-external-table-contract-untested
