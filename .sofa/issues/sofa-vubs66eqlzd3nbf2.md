---
schema: 1
id: sofa-vubs66eqlzd3nbf2
title: Introduce a typed read model for ledger accessors
type: chore
created: '2026-12-24T06:13:50Z'
author: sofa
source: null
external_ref: sofa:quality-review:4cf86bddf0dca651e502075e59bd55c4
links:
- type: duplicates
  target: sofa-car7a4jgq4lwallw
attachments: []
---

Work class: refactoring
Quality review: daily · review-state-resources · component ledger · component level
Location: src/diwan/__init__.py:Ledger.get / Ledger.usage / Ledger.reserved_with_pending / Ledger.holds
Observed: Encapsulation is broken at read boundaries: JSON column encodings and full table shapes are exposed to callers.
Expected: Callers receive decoded, typed records or accessor methods; raw storage column shapes stay private to the ledger.
Evidence: get returns `dict(row)` of the whole runs row; usage returns `[dict(row) for row in ... SELECT * FROM requests`]; reserved_with_pending returns a dict including encoded `pin`; holds returns json.loads of stored detail.
Suggested change: Define read-model dataclasses or dict builders that decode JSON columns and expose only documented fields; update callers such as the report and controller to consume them.
Impact: medium · Effort: l · Confidence: medium
Check/sensor: Accessor tests asserting decoded pin/receipt values; a source check that no module outside diwan indexes raw runs/requests row dicts.
Affected paths: src/diwan/__init__.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

get, usage, reserved_with_pending and holds return raw sqlite row dicts including JSON-encoded pin/receipt columns. Callers bind to column names and encodings so any layout change leaks to every client. Provide typed records or decoded accessors and keep raw row access private.
Finding key: ledger-raw-row-exposure
