---
schema: 1
id: sofa-ttdk2hyszt2am44y
title: Ledger module mixes schema, migrations, policy, lifecycle, and reporting in
  one 621-line file
type: chore
created: '2026-12-24T06:29:48Z'
author: sofa
source: null
external_ref: sofa:quality-review:bcb108c9252f43b5d37d2dac44c1d8f5
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-readability · component ledger · file level
Location: src/diwan/__init__.py:Ledger
Observed: A single class of ~39 methods covers schema creation and migration, connection lifecycle, pause control, admission, run lifecycle, request metering, holds, correction caps, model budget records, and reporting.
Expected: Storage/schema, admission policy, metering, and reporting live in separate modules with a narrow public facade, so each concern can be read and changed independently.
Evidence: One 621-line module carries schema DDL in `Ledger.create` (CREATE TABLE pool/runs/requests/corrections/events plus CONCURRENCY_INDEXES), online migrations in `__init__` (DROP INDEX slot, ALTER TABLE ADD COLUMN error/error_class/progress with duplicate-column tolerance), thread-local connection/transaction management (connection/transaction/close), budget and admission policy (admit, project_flat_rate_pin, classifier_pin), request lifecycle (begin_request/settle/complete/published), model-budget event records (exhaust_model/held_models), and a separate read-only reporting path with its own argparse CLI (report/main).
Suggested change: Extract schema/DDL + migrations into a storage module, isolate admission/budget policy (INDEPENDENT, classifier_pin, project_flat_rate_pin) into a policy module, keep request metering in its own unit, and move `report`/`main` to a read-only reporting module; keep `diwan` as a thin facade.
Impact: high · Effort: l · Confidence: high
Check/sensor: python -c "import inspect, diwan; print(len(inspect.getsource(diwan).splitlines()))" plus the diwan test suite (tests/diwan/) to confirm the split preserves behaviour
Affected paths: src/diwan/__init__.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

src/diwan/__init__.py holds unrelated responsibilities: DDL and online migrations in `Ledger.create`/`__init__`, thread-local connection/WAL management, admission and budget policy (`admit`, `project_flat_rate_pin`, `classifier_pin`), request lifecycle (`begin_request`, `settle`, `complete`), model-availability records (`exhaust_model`, `hold_model`), correction caps, and a separate argparse reporting CLI (`report`/`main`). Readers tracing one operation must scan the whole module, and a change to any one concern edits the same class. Split storage/schema, admission policy, request metering and reporting into separate modules and re-export a narrow facade from `diwan`.
Finding key: ledger-single-module-multi-responsibility
