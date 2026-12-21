---
schema: 1
id: sofa-eccpvkgqwkk3h2e5
title: Delivery bypasses ledger and Git APIs with raw SQL and direct ref updates
type: chore
created: '2026-12-21T06:31:19Z'
author: sofa
source: null
external_ref: sofa:quality-review:b2f7254e004ad21a9190647d0b333ab7
links:
- type: duplicates
  target: sofa-2w7akzmcnxojl6va
attachments: []
---

Work class: refactoring
Quality review: daily · review-behavior · component delivery · component level
Location: src/sofa/delivery.py:Delivery.__init__, Delivery.claim, Delivery.accept
Observed: delivery issues SQL against ledger-owned tables and mutates the experiment ref directly, with no ledger/candidate-checks API between them.
Expected: Delivery should ask the ledger/claim/ref owner to create/read rows and move the ref, so schema and ref invariants live in one component.
Evidence: Recorded observation: Delivery.__init__ runs "CREATE TABLE IF NOT EXISTS deliveries(...)"; claim reads "SELECT paused FROM pool" and "SELECT 1 FROM runs WHERE state NOT IN ('done','failed','cancelled')"; accept reads "SELECT * FROM deliveries WHERE item=?" and calls git(repo, "update-ref", REF, head, base).
Suggested change: Move delivery-table creation/read/write and claim/ref checks behind ledger and candidate_checks methods, then make Delivery depend on those methods rather than raw SQL and git update-ref.
Impact: high · Effort: l · Confidence: high
Check/sensor: rg 'CREATE TABLE|SELECT .* FROM (pool|runs|deliveries)|update-ref' src/sofa/delivery.py; add a delivery test with a fake ledger/store that fails if delivery executes raw SQL or calls git update-ref directly.
Affected paths: src/sofa/delivery.py, src/diwan/__init__.py, src/sofa/candidate_checks.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Delivery's admission/claim/accept paths own ledger-table schema and repository refs instead of using the ledger and candidate-checks interfaces. A schema or ref-policy change in those components can silently break delivery or allow an unchecked ref move.
Finding key: delivery-raw-sql-ref
