---
schema: 1
id: sofa-etoynknchh6tjkwc
title: Ledger freely queries tables it does not create (recovery_ops, deliveries,
  check_attempts)
type: chore
created: '2026-12-24T06:30:13Z'
author: sofa
source: null
external_ref: sofa:quality-review:da7ddf4cdc6feb9b6ca52cc5622b2e63
links:
- type: duplicates
  target: sofa-u3ziftrgz7lfqumt
attachments: []
---

Work class: refactoring
Quality review: daily · review-readability · component ledger · file level
Location: src/diwan/__init__.py:Ledger.active_event / Ledger.admit / report
Observed: `admit` does `UPDATE recovery_ops SET progress=? WHERE id=?` while `recovery_ops` only exists when another component created it; `report()` interprets deliveries/check_attempts columns directly.
Expected: The ledger touches only tables it owns; foreign state is supplied through an explicit interface or a separate reporting reader that declares the dependency.
Evidence: The ledger queries tables it never creates: active_event and admit read recovery_ops, and report() probes sqlite_master for 'deliveries', 'holds', 'recovery_ops' and joins check_attempts and json_extract(pin,'$.delivery_key'). Ledger.create creates none of recovery_ops, deliveries, check_attempts, so the ledger's correctness depends on schema owned by another component without a declared interface.
Suggested change: Give recovery/delivery a narrow accessor that the ledger calls instead of raw SQL, and move the cross-subsystem reporting queries out of the ledger module.
Impact: high · Effort: m · Confidence: high
Check/sensor: grep -n "recovery_ops\|deliveries\|check_attempts" src/diwan/__init__.py and the diwan test suite
Affected paths: src/diwan/__init__.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Correctness of the ledger depends on schema owned by other components with no declared interface: `admit` and `active_event` read/update `recovery_ops` (guarded only by a sqlite_master probe), and `report()` probes and joins `deliveries`, `holds`, `check_attempts`, and `json_extract(pin,'$.delivery_key')`. A reader of the ledger cannot know the invariants of those columns, and a schema change in recovery/delivery silently breaks admission or reporting. Move those reads behind owner-provided interfaces (or into the reporting module) rather than reaching into foreign tables.
Finding key: ledger-foreign-table-coupling
