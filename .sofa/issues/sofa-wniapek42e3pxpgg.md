---
schema: 1
id: sofa-wniapek42e3pxpgg
title: Separate ledger storage/durability from reporting and policy concerns
type: chore
created: '2026-12-24T06:16:07Z'
author: sofa
source: null
external_ref: sofa:quality-review:ecbe4645e21d2f3532e24f5c32807573
links:
- type: duplicates
  target: sofa-ttdk2hyszt2am44y
attachments: []
---

Work class: refactoring
Quality review: daily · review-data-durability · component ledger · class level
Location: src/diwan/__init__.py:Ledger; report
Observed: Storage invariants, business policy, and foreign-schema reads share one public surface and tests must reach internals.
Expected: Narrow storage/reporting abstractions with explicit schema ownership and failure handling; policy and reporting call those interfaces.
Evidence: Large class observations list ~39 methods, with create/__init__, admission, pause control, request metering, holds, model budget records, and report all on one object; report() probes sqlite_master and reads foreign tables such as deliveries, recovery_ops, check_attempts.
Impact: high · Effort: l · Confidence: medium
Check/sensor: Refactor behind tests; run the ledger/report suite (tests/diwan/*, tests/sofa/test_ledger_wedge_sweep.py, tests/sofa/test_report_*.py) and verify that report code no longer issues raw SQL against ledger-owned tables.
Affected paths: src/diwan/__init__.py, src/sofa/report.py, tests/sofa/test_report_ledger_shape.py, tests/sofa/test_ledger_wedge_sweep.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The ledger module combines connection/transaction management, migrations, admission policy, budget policy, holds, model-event bookkeeping, and reporting. For the durability perspective, software dependency and schema ownership are obscured; extracting storage/schema and reporting interfaces lets crash recovery and schema changes be reasoned about independently.
Finding key: ledger-separate-durability-reporting
