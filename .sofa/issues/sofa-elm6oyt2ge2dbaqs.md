---
schema: 1
id: sofa-elm6oyt2ge2dbaqs
title: Ledger exposes raw SQL access and unchecked transaction seams, letting callers
  bypass metering and ownership checks
type: chore
created: '2026-12-24T06:40:24Z'
author: sofa
source: null
external_ref: sofa:quality-review:83467a578f3f3ef316a8d3dacd15de6a
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-access-control · component ledger · component level
Location: src/diwan/__init__.py:Ledger.transaction
Observed: A caller holding a `Ledger` or the file path can mint settled spend, retire runs, or alter the pool with no check on the caller's actor, the run's ownership, or the receipt's consistency; the only enforcement lives in whichever wrapper method a cooperative caller chose.
Expected: Writes that affect money or run ownership should be reachable only through Ledger methods that enforce the metering/ownership policy, or through an explicitly documented privileged seam; reporting should use a read-only connection that rejects writes and decodes pins through shared helpers.
Evidence: `Ledger.transaction()` is used by tests/diwan/test_ledger_prior_runs.py:_run and tests/diwan/test_ledger_reported_cost.py:row to execute INSERT/SELECT directly against `runs` and `requests`. Existing smell observations record that sofa/delivery.py, sofa/decisions.py, sofa/backup.py, sofa/runner.py and sofa/improvements.py issue raw SQL against the same tables, including writes during a ledger transaction (`sofa/backup.py:_sweep` creates `raw_copies` inside it). One of those direct writes also sets `state='done'` or 'settled' without going through admit/settle.
Suggested change: Split the ledger API into (a) policy methods that own all writes with actor/ownership checks, (b) a `read_only()` connection used by report/dashboard that sets `PRAGMA query_only=ON` and exposes typed row access, and (c) a private `_transaction()` seam used only by ledger methods and tests, with a guard that rejects writes from callers not holding an admission/settlement context.
Impact: high · Effort: m · Confidence: high
Check/sensor: Add a test that opens the ledger via the reporting/read-only path and asserts a write raises `sqlite3.OperationalError`; audit direct `INSERT/UPDATE` on `runs`, `requests`, `pool` outside `diwan` with `grep -rn "INSERT INTO requests\|UPDATE runs\|UPDATE pool" src/`.
Affected paths: src/diwan/__init__.py, src/sofa/report.py, src/sofa/dashboard.py, tests/diwan/test_ledger_prior_runs.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The component's security-relevant access control rests on Ledger methods, but the public `transaction()` context manager hands every caller a raw SQLite connection. Other modules already use it to write runs, requests and pool state directly (for example tests and sofa.report/dashboard rely on the ledger file alone). That means the authorization policy in `admit`/`settle`/`set_budget` is advisory: any caller with the ledger path can insert a settled request at cost 0, mark a run done, or clear a pause without passing the budget, receipt or ownership checks. The report readers are read-only, but the ledger object itself has no read-only or scoped façade for reporting, so report consumers are forced to re-implement schema probing and state literals.
Finding key: ledger-raw-transaction-bypasses-policy
