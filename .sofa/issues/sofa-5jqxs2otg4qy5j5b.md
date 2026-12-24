---
schema: 1
id: sofa-5jqxs2otg4qy5j5b
title: Give the pin dict one typed accessor instead of ad-hoc json.loads chains
type: chore
created: '2026-12-24T06:18:22Z'
author: sofa
source: null
external_ref: sofa:quality-review:325e9395477e3c5cedac4a568ea83eb2
links:
- type: duplicates
  target: sofa-vrbcms2qsmy5csdr
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-contract · component ledger · component level
Location: src/diwan/__init__.py:Ledger.settle; Ledger.begin_request; classifier_pin; project_flat_rate_pin
Observed: ~7 sites decode and probe the raw JSON pin with untyped dict access and duplicated key literals.
Expected: One owner of the pin's field set and decode (a small record/accessor or helpers like `routes_of(pin)`, `allowance_of(pin)`, `decode_pin(row)`) used by all sites; unknown/misspelled keys detectable.
Evidence: `settle` does `json.loads(db.execute("SELECT pin FROM runs WHERE id=?", (q["run"],)).fetchone()[0])`; `begin_request` does `json.loads(r["pin"])["routes"]`; `classifier_pin`/`project_flat_rate_pin` re-read `.get("routes")`, `.get("classifier_slot")`, `.get("claim_actor")`, `pin["reserve_usd"]`; the concurrency index uses `json_extract(pin,'$.classifier_slot')`.
Suggested change: Introduce a `Pin` accessor (or a small module of pin helpers plus a `decode_pin(raw)` that returns None on undecodable input) and route `settle`, `begin_request`, `admit`, `defer_local_attempt`, `retire_local_attempt`, `classifier_pin`, `project_flat_rate_pin` through it.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: tests/diwan/test_ledger_max_input_units.py and tests/sofa/test_ledger_wedge_sweep.py (malformed-pin case) plus grep for `json.loads` of the pin column
Affected paths: src/diwan/__init__.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The 'pin' is a bare dict with magic keys re-validated ad hoc across the module: `json.loads(db.execute("SELECT pin FROM runs WHERE id=?", ...).fetchone()[0])` in `settle`, `json.loads(r["pin"])["routes"]` and `.get("allowance", 0)` in `begin_request`, `json_extract(pin,'$.classifier_slot')` in the concurrency index, plus `pin.get("routes", [])`, `pin.get("classifier_slot")`, `pin.get("claim_actor") == PROJECT_ACTOR`, `pin.get("step") == 'separate-defects'`, `pin["reserve_usd"]`, `pin.get("allowance", 0)`, `json_extract(pin,'$.delivery_key')`. Misspelled keys silently fall back to defaults and the pin's field set/invariants have no owner. Extract the pin decode + field access into a small accessor/typed object owner so callers stop walking Ledger -> connection -> cursor -> row -> JSON text -> dict, and so a renamed pin field breaks one place.
Finding key: ledger-pin-primitive-obsession
