---
schema: 1
id: sofa-amknjjn5hnlxhfzf
title: Split Ledger's storage, policy and reporting responsibilities behind narrow
  collaborators
type: chore
created: '2026-12-24T06:06:02Z'
author: sofa
source: null
external_ref: sofa:quality-review:176709cb905a96baeac0b9f98baa6961
links:
- type: duplicates
  target: sofa-wcvo4j467xkb2t6m
attachments: []
---

Work class: refactoring
Quality review: daily · review-component-design · component ledger · component level
Location: src/diwan/__init__.py:Ledger
Observed: One module/class mixes schema migration, connection pooling, admission policy, provider model bookkeeping, failure classification and a reporting CLI; there is no boundary a caller or a change can be scoped to.
Expected: Each responsibility has a named owner and a narrow interface: storage/schema+migration, admission and budget policy, run/request lifecycle, model-availability records, and the read-only report reader. Callers depend on only the collaborator they need.
Evidence: Smells recorded: 'large class' (single class holding ~39 methods in a 621-nonblank-line module: create, __init__ DDL+ALTERs+index creation, connection, transaction, close, __del__, pause/resume/clear_*, admit, get/cancel/abandon/defer_local_attempt/retire_local_attempt/complete/published, begin_request/not_sent/settle/usage, hold/unhold/holds/check_holds, correction, exhaust_model/exhausted_until/hold_model/held_models/requests_since, reserved_with_pending/unsettled_reservations/remaining, plus `report`/`main` CLI); 'multifaceted abstraction' — '`correction` and `settle` have no data or collaborator overlap yet sit on one type'; 'divergent change' — storage layout changes (create()), legacy migration (__init__: DROP INDEX slot + three ALTERs), and failure-text policy (retire_local_attempt) all force edits in the same class.
Suggested change: Extract (a) a schema/migration module owning CREATE TABLE, PRAGMA probes and the ALTER/index list, (b) an admission/budget policy module owning classifier_pin/project_flat_rate_pin, step-name sets, provider rules and 'unreconciled provider request', (c) a model-availability store for exhaust/hold pairs, (d) a read-only report reader module, leaving Ledger as the connection + run/request lifecycle façade delegating to them.
Impact: high · Effort: xl · Confidence: high
Check/sensor: Structural check on src/diwan/__init__.py (or its split modules): no single class defines DDL/migration plus admission plus provider-policy constants plus report readers; existing tests tests/diwan/test_ledger_*.py and tests/sofa/test_report_*.py must pass against the extracted collaborators.
Affected paths: src/diwan/__init__.py, tests/diwan/test_ledger_set_budget.py, tests/diwan/test_ledger_prior_runs.py, tests/sofa/test_report_ledger_shape.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

src/diwan/__init__.py is one 621-nonblank-line module and one ~39-method `Ledger` class that owns schema DDL and online migration, thread-local connection/WAL lifecycle, pool pause control, admission/budget policy (including provider/workflow constants), run lifecycle, request metering, holds, model-exhaustion bookkeeping, correction caps and a read-only report path with its own argparse CLI. The same type is the entry point for unrelated clients (operator pause, provider metering, recovery inventory, reporting). Any change for one reason edits this class and every caller binds to raw row dicts; change to any single concern is risky because nothing is isolated.
Finding key: ledger-large-class-split
