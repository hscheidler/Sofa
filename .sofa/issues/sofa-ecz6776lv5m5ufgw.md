---
schema: 1
id: sofa-ecz6776lv5m5ufgw
title: Ledger is one large class mixing schema, migration, budget policy, lifecycle,
  metering and reporting
type: chore
created: '2026-12-24T06:22:44Z'
author: sofa
source: null
external_ref: sofa:quality-review:b0d2fd1749e4e6a1a5e304bdbdd58f09
links:
- type: duplicates
  target: sofa-ttdk2hyszt2am44y
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-consumer-fit · component ledger · component level
Location: src/diwan/__init__.py:Ledger
Observed: One class is the only handle for unrelated consumer tasks; policy, schema, and failure classification are entangled.
Expected: Separated collaborators behind the same public facade: a schema/migration unit, a budget/admission policy unit, a run/request store, and a reporter; callers depend only on the slice they use.
Evidence: `Ledger.create` builds the runs/requests/corrections/events DDL plus `CONCURRENCY_INDEXES`; `__init__` runs `DROP INDEX IF EXISTS slot` and three `ALTER TABLE ADD COLUMN` migrations; `connection`/`transaction`/`close`/`__del__` manage thread-local state; `admit`, `project_flat_rate_pin`, `classifier_pin` carry budget/provider policy (step names, 'strata'/'openrouter' rules, `:free` suffix); `retire_local_attempt` does a function-local `from sofa.failure import classify, clean, read_worker_error` and reads the pin's `step_log` to classify failure text; `report()` is a separate CLI entry point in the same module.
Suggested change: Extract schema/migration, budget policy (pins/limits), and reporting into separate modules with the Ledger class composed from them; keep the existing public method names as thin delegations to avoid breaking the current consumers.
Impact: high · Effort: xl · Confidence: medium
Check/sensor: tests/diwan/test_ledger_reported_cost.py:test_open_migrates_an_existing_requests_table and tests/sofa/test_report_ledger_shape_surface.py exercise the slices; module line/method counts and import fan-out can be re-measured after extraction.
Affected paths: src/diwan/__init__.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

A single 621-line class holds ~39 methods spanning DDL and online migration, thread-local connection handling, pause control, admission/budget policy, run lifecycle, provider metering, model-availability bookkeeping and reporting reads. Consumers cannot depend on one concern without pulling in the class's whole surface, and changes for unrelated reasons land on the same type.
Finding key: ledger-large-class-mixed-responsibilities
