---
schema: 1
id: sofa-rcl6jzyy6wylcohz
title: Break the ledger's dependency on schema it does not own (recovery_ops and report-only
  tables)
type: chore
created: '2026-12-24T06:04:01Z'
author: sofa
source: null
external_ref: sofa:quality-review:ff3d4359ae67f4167c7ed6e8445f8ca5
links:
- type: duplicates
  target: sofa-y72igrtwzk446tut
attachments: []
---

Work class: refactoring
Quality review: daily · review-behavior · component ledger · component level
Location: src/diwan/__init__.py:Ledger.active_event / Ledger.admit / report
Observed: The ledger writes/reads tables owned by other components; the write path (`admit`, `settle`) lacks the existence probe the read path uses.
Expected: Either the ledger owns and creates every table it writes, or cross-component writes go through a declared interface with a consistent existence guard so a ledger-only database never fails in admit/settle.
Evidence: `Ledger.create` builds only pool/runs/requests/corrections/events (plus CONCURRENCY_INDEXES). `active_event` and `report` gate on `sqlite_master` for `recovery_ops`, but `admit` and `settle` run `UPDATE recovery_ops SET progress=? WHERE id=?` without that gate; `report()` selects from `deliveries`, `holds`, `recovery_ops` and `check_attempts` after only probing for their presence.
Suggested change: Centralize optional-table access (exists-probe + conditional UPDATE/SELECT) in one helper used by active_event/admit/settle/report, or inject the recovery_ops writer so the ledger does not hard-code another component's table.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: Run `Ledger.create(path, ...)` then `admit(...)`/`begin_request`/`settle` with a progress-bearing request (as tests/diwan/test_ledger_max_output_units.py does) on a schema lacking recovery_ops; assert no OperationalError.
Affected paths: src/diwan/__init__.py, tests/diwan/test_ledger_max_output_units.py, tests/sofa/test_report_foreign_ledger_gate.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

`Ledger.active_event`, `Ledger.admit` and `report()` read or write tables that `Ledger.create` never creates: `recovery_ops` is only touched after a conditional `SELECT 1 FROM sqlite_master ... name='recovery_ops'` probe in `active_event` and `report`, yet `admit` and `settle` execute `UPDATE recovery_ops SET progress=? WHERE id=?` unconditionally; `report()` additionally probes for `deliveries`, `holds`, `recovery_ops` and joins `check_attempts` and `json_extract(pin,'$.delivery_key')`. The ledger's correctness therefore depends on another component's schema with no declared interface, so a request admitted on a ledger where recovery_ops is absent (e.g. a freshly `Ledger.create`d file, as in tests/diwan/*) risks an OperationalError from `admit`. Guard the optional-table writes behind the same existence check the reads use, or move those writes behind an explicit injected interface owned by the recovery component.
Finding key: ledger-foreign-schema-writes
