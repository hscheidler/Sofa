---
schema: 1
id: sofa-643zwqnffbde64hj
title: Replace raw SQL over ledger.runs in _prior_model_session with a ledger-owned
  prior-attempt query
type: chore
created: '2026-12-20T04:21:54Z'
author: sofa
source: null
external_ref: sofa:quality-review:a7b77e3c555387e0d316346f6a7e818c
links:
- type: duplicates
  target: sofa-nexezlhdk75wqi7f
attachments: []
---

Work class: refactoring
Quality review: daily · review-data-durability · component runner · class level
Location: src/sofa/runner.py:_prior_model_session
Observed: Runner holds persistence knowledge (table, columns, state vocabulary, ordering rule) that belongs to the ledger; any schema change breaks resume silently and is indistinguishable from 'no prior attempt'.
Expected: The ledger exposes a public query such as prior_runs(item, step, exclude=run, states=..., limit=8) returning typed records (or a documented error); runner logs/handles the failure instead of swallowing it, and reads no SQL or table names.
Evidence: `with ledger.transaction() as db: rows = db.execute("SELECT id,pin,error_class FROM runs WHERE item=? AND step=? AND id<>? AND state IN ('failed','cancelled') ORDER BY rowid DESC LIMIT 8", (pin.get("item"), pin.get("step"), run)).fetchall()` wrapped in `except Exception: return None`; the code then filters on row['error_class'] and decodes row['pin'] itself.
Suggested change: Add Ledger.prior_runs(...) (and a typed PriorRun record) inside diwan; in _prior_model_session call it and on error log a warning or return a reason instead of silently disabling resume.
Impact: medium · Effort: m · Confidence: high
Check/sensor: Add a test in tests/sofa/test_runner.py that passes a ledger double exposing only ledger.get/transaction-free public methods to _prior_model_session; today it returns None silently, after the change it should use the new public query. Add a migration/schema-rename test in tests/diwan that proves the query stays valid across the ledger's supported schema.
Affected paths: src/sofa/runner.py, src/diwan/__init__.py
Heatmap context: component score 0.0 (status provisional, coverage 0.0737)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

_prior_model_session opens ledger.transaction() and executes SQL against the ledger's private schema: table `runs`, columns id/pin/error_class, item/step/state literals and rowid ordering. This makes session-resume durability depend on an unversioned internal layout held outside the ledger. The failure path is `except Exception: return None`, so a schema migration, renamed state, or temporary DB lock silently disables resume (the next attempt starts blind) with no log or observable signal.
Finding key: runner-prior-session-raw-sql
