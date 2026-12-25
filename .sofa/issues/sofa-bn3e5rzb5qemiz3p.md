---
schema: 1
id: sofa-bn3e5rzb5qemiz3p
title: Rename units() to something that states the unit conversion
type: chore
created: '2026-12-24T06:19:50Z'
author: sofa
source: null
external_ref: sofa:quality-review:3330d9a3dada805a7a1f0f7d5523b7a3
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-contract · component ledger · component level
Location: src/diwan/__init__.py:units
Observed: Function name does not convey the unit or the conversion.
Expected: Name states the unit (e.g. `pico_usd`) or keep `units` as a deprecated alias during migration.
Evidence: `def units(usd)` returns `int(Decimal(str(usd)) * 10**12)`; tests/diwan/test_ledger_reported_cost.py and test_ledger_set_budget.py call `units(...)` to compute expected stored integers.
Suggested change: Rename to `pico_usd` and update callers/tests; optionally keep `units = pico_usd` as a compatibility alias.
Impact: low · Effort: s · Confidence: medium
Check/sensor: grep -rn 'units(' src tests | head; tests/diwan/test_ledger_set_budget.py still passes with the renamed call
Affected paths: src/diwan/__init__.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

`units(usd)` converts a USD amount to integer pico-dollars, but the name says neither the target unit nor that it is a conversion, so callers and error paths (`'USD amount outside the ledger's exact precision/range'`) must be read to learn what it returns. The function is part of the module's public surface (exported and used by tests). A name like `pico_usd(usd)` makes the unit part of the API contract.
Finding key: ledger-units-mysterious-name
