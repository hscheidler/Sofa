---
schema: 1
id: sofa-ftrvbnciemd3z5px
title: Name the pico-dollar scale and range bounds used by units() and remaining()
type: chore
created: '2026-12-24T06:19:28Z'
author: sofa
source: null
external_ref: sofa:quality-review:ba578a76f23a49e71d6c832483653444
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-contract · component ledger · component level
Location: src/diwan/__init__.py:units; Ledger.remaining
Observed: Money scale and range bound embedded as magic numbers.
Expected: Named constants (PICO_PER_USD = 10**12, PICO_MAX = 2**62) used by both functions.
Evidence: `amount = Decimal(str(usd)) * 10**12` and `not 0 <= amount < 2**62` in `units`; `10**12` repeated in `remaining`.
Suggested change: Add `PICO_PER_USD = 10**12` and `PICO_MAX = 2**62` at module level and use them in `units` and `remaining`.
Impact: low · Effort: s · Confidence: high
Check/sensor: tests/diwan/test_ledger_reported_cost.py asserts reported_cost == 4064780000 (the pico conversion); grep the literals
Affected paths: src/diwan/__init__.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

`units()` and `remaining()` embed the pico-dollar scale `10**12` and the range bound `2**62` as inline literals. These are the contract of the ledger's integer money representation (the tests compute expected costs via `units()`), so a change to the scale or range silently changes every stored cost. Give them named constants.
Finding key: ledger-pico-magic-numbers
