---
schema: 1
id: sofa-7ba9be63f7fe36a76e4732d27fb2d0bc
title: Unsettled/pending readers duplicate one query under two public names while
  callers bind to raw storage rows
type: task
created: '2026-12-24T08:38:25Z'
author: sofa
source: null
external_ref: sofa:task:sofa-7ba9be63f7fe36a76e4732d27fb2d0bc
links:
- type: parent-child
  target: sofa-car7a4jgq4lwallw
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-consumer-fit · component ledger · component level
Location: src/diwan/__init__.py:Ledger.get / Ledger.usage / Ledger.reserved_with_pending / Ledger.unsettled_reservations
Observed: Consumers receive raw row dicts / encoded JSON strings and two names front one query; pin decoding is re-implemented at every site.
Expected: One read accessor per consumer task, returning decoded record objects (or at least a typed pin accessor), with a single canonical name; consumers never issue SQL or json.loads of a pin.
Evidence: `unsettled_reservations` body is `return self.reserved_with_pending()` and its docstring says 'One reader under the older name: ``reserved_with_pending`` is the same read-only query'. `get` returns `dict(row)` of the whole runs row with `pin`/`output` still encoded strings; `usage` returns `[dict(row) for row in ... SELECT * FROM requests ...]`; `reserved_with_pending` returns the row dict including the encoded `pin` string. `Ledger.settle` does `json.loads(db.execute("SELECT pin FROM runs WHERE id=?", (q["run"],)).fetchone()[0])`, and pin parsing recurs in `begin_request`, `admit`, `defer_local_attempt`, `retire_local_attempt` (~7 sites).
Suggested change: Collapse `unsettled_reservations` into `reserved_with_pending` (or provide a deprecation shim), and introduce decoded record types (RunRecord, RequestRecord, Pin) returned by `get`/`usage`/`reserved_with_pending` so pin parsing lives in one place; migrate the in-scope callers (report, dashboard, controller, runner) to them.
Impact: high · Effort: m · Confidence: medium
Check/sensor: tests/diwan/test_ledger_prior_runs.py and tests/sofa/test_reserved_with_pending_reader.py; add a caller-surface test asserting decoded records and adding a grep check that `json_extract(pin` / `json.loads(row["pin"])` appears only in diwan.
Affected paths: src/diwan/__init__.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Consumers of the ledger need to answer a small set of read tasks (what reservations are unsettled, what a run's usage is, what the run record looks like). Today several public accessors expose raw SQLite rows and JSON-encoded pin strings, and one query has two public names. This forces every sofa caller (report, dashboard, controller, runner, recovery) to re-encode column names and pin parsing, and makes a schema rename a cross-component break rather than a ledger-local edit.
Finding key: duplicate-raw-row-accessors

Pinned intake evidence: {"expected":"One read accessor per consumer task, returning decoded record objects (or at least a typed pin accessor), with a single canonical name; consumers never issue SQL or json.loads of a pin.","location":"src/diwan/__init__.py:Ledger.get / Ledger.usage / Ledger.reserved_with_pending / Ledger.unsettled_reservations","observed":"Consumers receive raw row dicts / encoded JSON strings and two names front one query; pin decoding is re-implemented at every site.","revision":"f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933","scenario":"Consumers of the ledger need to answer a small set of read tasks (what reservations are unsettled, what a run's usage is, what the run record looks like). Today several public accessors expose raw SQLite rows and JSON-encoded pin strings, and one query has two public names. This forces every sofa caller (report, dashboard, controller, runner, recovery) to re-encode column names and pin parsing, and makes a schema rename a cross-component break rather than a ledger-local edit.","sensor":"tests/diwan/test_ledger_prior_runs.py and tests/sofa/test_reserved_with_pending_reader.py; add a caller-surface test asserting decoded records and adding a grep check that `json_extract(pin` / `json.loads(row[\"pin\"])` appears only in diwan."}
