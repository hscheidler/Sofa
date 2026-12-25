---
schema: 1
id: sofa-fa2a692cd62fa30e5f4940bd0debb3e1
title: Ledger queries tables and columns owned by recovery/delivery without a declared
  interface and without checking they exist before mutating
type: task
created: '2026-12-24T22:17:55Z'
author: sofa
source: null
external_ref: sofa:task:sofa-fa2a692cd62fa30e5f4940bd0debb3e1
links:
- type: parent-child
  target: sofa-u3ziftrgz7lfqumt
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-access-control · component ledger · component level
Location: src/diwan/__init__.py:Ledger.admit
Observed: Admission/settlement mutate another component's table from inside the ledger's transaction and will fail or silently no-op depending on creation order; the guard condition (`recovery_ops` state in submitted/running/backoff) is enforced by a reader whose table may not exist.
Expected: Either the ledger owns the recovery/delivery schema it checks (create it in `Ledger.create` with migrations) or it consumes a narrow interface supplied at construction (e.g. a `recovery_state(item)` collaborator) and treats absence as a defined state rather than an exception mid-write.
Evidence: Smell observations: '`active_event` and `admit` read `recovery_ops` ... admit does `UPDATE recovery_ops SET progress=? WHERE id=?`, settle does the same', while `Ledger.create` creates only `pool/runs/requests/corrections/events`; `recovery_ops`, `deliveries`, `check_attempts` are created in `sofa/recovery.py` and `sofa/delivery.py` and written inside `sofa/backup.py:_sweep`. `report()` guards with `SELECT 1 FROM sqlite_master`, the mutators do not.
Suggested change: Declare the cross-component tables in one schema module used by `Ledger.create` (or pass a recovery-state accessor into `Ledger`), probe existence before any `UPDATE`, and make absence an explicit error at construction rather than an `OperationalError` during admission.
Impact: medium · Effort: l · Confidence: high
Check/sensor: `python -m unittest tests.diwan.test_ledger_max_input_units tests.diwan.test_ledger_reported_cost` on a `Ledger.create`-only file does not cover `admit` with a recovery pin; add a test that admits a run with a `recovery_event` pin on a fresh ledger and asserts no `OperationalError`; `grep -n "recovery_ops" src/diwan/__init__.py`.
Affected paths: src/diwan/__init__.py, src/sofa/recovery.py, src/sofa/delivery.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

`Ledger.active_event`, `admit`, `settle`, `retire_local_attempt` and the reporting path read and write `recovery_ops`, `deliveries`, `check_attempts` and `raw_copies`, none of which `Ledger.create` creates. `active_event` and `report` probe `sqlite_master` before reading, but the mutating sites (`UPDATE recovery_ops SET progress=?`) do not. On a ledger created by `Ledger.create` without those tables, admission or settlement therefore raises `OperationalError` mid-transaction — or, worse, succeeds when the table was created by some other writer with a different schema. The schema is shared across components by convention only, so access decisions (e.g. whether a recovery operation is live and blocks admission) are evaluated against state owned elsewhere and can drift.
Finding key: ledger-writes-foreign-recovery-tables

Pinned intake evidence: {"expected":"Either the ledger owns the recovery/delivery schema it checks (create it in `Ledger.create` with migrations) or it consumes a narrow interface supplied at construction (e.g. a `recovery_state(item)` collaborator) and treats absence as a defined state rather than an exception mid-write.","location":"src/diwan/__init__.py:Ledger.admit","observed":"Admission/settlement mutate another component's table from inside the ledger's transaction and will fail or silently no-op depending on creation order; the guard condition (`recovery_ops` state in submitted/running/backoff) is enforced by a reader whose table may not exist.","revision":"f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933","scenario":"`Ledger.active_event`, `admit`, `settle`, `retire_local_attempt` and the reporting path read and write `recovery_ops`, `deliveries`, `check_attempts` and `raw_copies`, none of which `Ledger.create` creates. `active_event` and `report` probe `sqlite_master` before reading, but the mutating sites (`UPDATE recovery_ops SET progress=?`) do not. On a ledger created by `Ledger.create` without those tables, admission or settlement therefore raises `OperationalError` mid-transaction \u2014 or, worse, succeeds when the table was created by some other writer with a different schema. The schema is shared across components by convention only, so access decisions (e.g. whether a recovery operation is live and blocks admission) are evaluated against state owned elsewhere and can drift.","sensor":"`python -m unittest tests.diwan.test_ledger_max_input_units tests.diwan.test_ledger_reported_cost` on a `Ledger.create`-only file does not cover `admit` with a recovery pin; add a test that admits a run with a `recovery_event` pin on a fresh ledger and asserts no `OperationalError`; `grep -n \"recovery_ops\" src/diwan/__init__.py`."}
