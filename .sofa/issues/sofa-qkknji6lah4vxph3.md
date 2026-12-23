---
schema: 1
id: sofa-qkknji6lah4vxph3
title: Move delivery's ledger SQL and ref updates behind an owner interface
type: chore
created: '2026-12-21T06:53:11Z'
author: sofa
source: null
external_ref: sofa:quality-review:853b45d513e7a8cdb58bc51674cc3ee0
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-readability · component delivery · file level
Location: src/sofa/delivery.py:Delivery.__init__, Delivery.claim, Delivery.accept
Observed: Raw SQL against ledger tables and a direct ref write sit inside the delivery workflow code, with no interface marking the boundary.
Expected: Delivery calls named ledger/acceptance operations; the deliveries/pool/runs schema and the ref update are owned by one component.
Evidence: Delivery.__init__ runs `CREATE TABLE IF NOT EXISTS deliveries(...)`; claim reads `SELECT paused FROM pool` and `SELECT 1 FROM runs WHERE state NOT IN ('done','failed','cancelled')`; accept reads `SELECT * FROM deliveries WHERE item=?` and updates the ref with `git(repo, "update-ref", REF, head, base)`.
Suggested change: Add ledger methods (ensure_delivery_table/delivery_row, pool_paused, active_run_exists, record_acceptance) and call them from Delivery; keep the ref update in the acceptance unit rather than inside the workflow class.
Impact: medium · Effort: l · Confidence: high
Check/sensor: grep -n 'db.execute\|CREATE TABLE' src/sofa/delivery.py should drop to zero; ledger-level tests (python -m unittest tests.diwan) plus tests.sofa.test_delivery cover the displaced operations
Affected paths: src/sofa/delivery.py, src/diwan/__init__.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Delivery creates and queries ledger tables and mutates the experiment ref directly, so reading claim()/accept() requires knowing the pool, runs and deliveries schemas while reading a workflow module. The storage knowledge also makes the module's navigation misleading: the reader cannot tell where delivery state actually lives. An explicit ledger/store API (create/read delivery rows, ask whether the pool is paused, whether active runs exist, record the accepted ref) would keep the schema in one place.
Finding key: delivery-ledger-sql-intimacy
