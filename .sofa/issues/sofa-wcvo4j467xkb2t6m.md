---
schema: 1
id: sofa-wcvo4j467xkb2t6m
title: Split Ledger into schema, admission/policy, and reporting units
type: chore
created: '2026-12-24T06:10:11Z'
author: sofa
source: null
external_ref: sofa:quality-review:8755cfb7f9667e64b6d36eb7f7d7264a
links:
- type: duplicates
  target: sofa-ttdk2hyszt2am44y
attachments: []
---

Work class: refactoring
Quality review: daily · review-state-resources · component ledger · component level
Location: src/diwan/__init__.py:Ledger
Observed: One class and one module own storage layout, migration, concurrency indexes, budget policy, recovery control, metering and reporting, all sharing only the SQLite connection.
Expected: Storage schema, admission/budget policy, run/request lifecycle and reporting are separate units with narrow interfaces; schema changes cannot require editing policy code.
Evidence: Ledger holds ~39 methods; create() builds pool/runs/requests/corrections/events DDL plus CONCURRENCY_INDEXES, __init__ performs legacy index drop and three ALTER migrations, and the same class owns admit/budget, pause/resume, begin_request/settle, exhaust_model/hold_model and report().
Suggested change: Move DDL and migration statements into a schema module/function, pause-clearing into one helper with a boot/idle parameter, budget calculation into an admission helper, and reporting reads into a report module; keep Ledger as a thin facade delegating transaction and lifecycle operations.
Impact: high · Effort: xl · Confidence: high
Check/sensor: Inspect the public surface of diwan with an AST/import check that no single class exceeds the agreed method/line budget, and run the existing diwan and sofa ledger/report suites after extraction.
Affected paths: src/diwan/__init__.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

src/diwan/__init__.py concentrates DDL/migrations, thread-local connection management, admission and budget policy, run lifecycle, request metering, model-hold bookkeeping, correction caps and a separate reporting CLI in one ~621-line class. Changes to unrelated concerns force edits in the same class and make the invariants of each state machine hard to verify in isolation. Extract schema/migration ownership, pool pause policy, admission/budget calculation, run/request lifecycle and reporting reads into cohesive collaborators behind the existing Ledger facade.
Finding key: ledger-god-class
