---
schema: 1
id: sofa-ywliiobku3tsqgaz
title: Replace string-literal run/request states with named constants or a single
  state vocabulary
type: chore
created: '2026-12-24T06:18:00Z'
author: sofa
source: null
external_ref: sofa:quality-review:bea9ae54dbcdab8012184655eab111fe
links:
- type: duplicates
  target: sofa-fnbefjmdixdsz6c2
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-contract · component ledger · component level
Location: src/diwan/__init__.py:CONCURRENCY_INDEXES; Ledger.admit; Ledger.cancel; Ledger.complete
Observed: Repeated switch on state names expressed as unvalidated SQL string literals across ~12 methods.
Expected: A single set of run-state and request-state constants (and an `ACTIVE`/`TERMINAL` predicate) that the SQL strings and guards reference.
Evidence: `CONCURRENCY_INDEXES` embeds `state NOT IN ('done','failed','cancelled')` twice; `admit`, `resume`, `clear_unreconciled_pause`, `cancel`, `begin_request`, `defer_local_attempt`, `retire_local_attempt`, `complete`, `published`, `abandon` each inline a state literal in SQL.
Suggested change: Define module-level constants (e.g. RUN_DONE/RUN_FAILED/RUN_CANCELLED/RUN_RESERVED/RUN_PUBLISHING and a TERMINAL_STATES tuple) and interpolate them into the SQL strings and guard comparisons; add a helper that builds the `state NOT IN (...)` clause from TERMINAL_STATES.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: tests/diwan/test_ledger_prior_runs.py and tests/sofa/test_ledger_wedge_sweep.py exercise the state guards; grep the literals to confirm a single definition site
Affected paths: src/diwan/__init__.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The run state machine is re-encoded as SQL string literals in a dozen methods: `state NOT IN ('done','failed','cancelled')` appears in the two CONCURRENCY_INDEXES statements, `admit`, `resume`, `clear_unreconciled_pause`; `state='reserved'` guards appear in `cancel`, `begin_request`, `defer_local_attempt`, `retire_local_attempt`, `complete`; `state='publishing'` appears in `complete`, `published`, `abandon`. Adding or renaming a state requires editing every dispatch point in lockstep, and a typo in one literal silently makes a guard always-false rather than raising. Introduce named constants / a single terminal-vs-active predicate helper so the vocabulary has one owner.
Finding key: ledger-state-literal-switch
