---
schema: 1
id: sofa-jcvetxhayyimnzjd
title: Ledger reads and writes tables owned by other components with no declared interface
type: chore
created: '2026-12-24T06:22:17Z'
author: sofa
source: null
external_ref: sofa:quality-review:ee6bf6005909d07217041e1f3ca9cc6a
links:
- type: duplicates
  target: sofa-etoynknchh6tjkwc
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-consumer-fit · component ledger · component level
Location: src/diwan/__init__.py:Ledger.active_event / Ledger.admit / report
Observed: Cross-component SQL duplicates the ledger's schema and state vocabulary; the ledger also reads schema it does not own.
Expected: One owner per table with a narrow public method; consumers (report, decisions, delivery, runner) call ledger APIs instead of SQL, and tables owned by recovery/delivery either move into the ledger's schema or are reached through a declared collaborator.
Evidence: `report()` probes `sqlite_master` for 'deliveries', 'holds', 'recovery_ops' and joins `check_attempts` and `sqlite_master`-gated tables; `active_event` and `admit` read/update `recovery_ops` (never created by `Ledger.create`). Elsewhere `sofa/decisions.py:adopt_pending` runs `SELECT id,output FROM runs WHERE item=? AND trace=? AND state='done'`, `sofa/delivery.py` runs `SELECT paused FROM pool`, `sofa/runner.py:_prior_model_session` runs its own `SELECT id,pin,error_class FROM runs ...` (the very query `PRIOR_RUNS_QUERY` already centralises in diwan), and `sofa/report.py:_ledger` re-implements the ledger column contract.
Suggested change: Give the ledger a public method for each consumer task (pool pause state, run lookup by item/step, accepted deliveries, recovery progress) and migrate the listed modules to it; drop `report()`'s knowledge of tables it does not own or route it through those methods.
Impact: high · Effort: l · Confidence: high
Check/sensor: grep for `FROM runs` / `FROM requests` / `FROM pool` outside src/diwan; tests/diwan/test_ledger_prior_runs.py already pins the prior-runs seam — extend that pattern to the other call sites.
Affected paths: src/diwan/__init__.py, src/sofa/report.py, src/sofa/delivery.py, src/sofa/decisions.py, src/sofa/runner.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The ledger's correctness depends on tables it never creates (`recovery_ops`, `deliveries`, `check_attempts`), and several sibling modules (report, decisions, delivery, runner, controller, improvements, backup) execute raw SQL against `runs`/`requests`/`pool`. Consumers therefore cannot rely on a stable API and a schema change ripples across components; the report entry point in particular reconstructs other subsystems' projections.
Finding key: raw-sql-crosses-ledger-boundary
