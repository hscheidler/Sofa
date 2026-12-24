---
schema: 1
id: sofa-c4oefyejsodqvtg4
title: Settle's positional token arguments invite transposition; expose them as named
  or structured inputs
type: chore
created: '2026-12-24T06:20:19Z'
author: sofa
source: null
external_ref: sofa:quality-review:b3a945d36b8e44f8e6013ba7922727db
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-contract · component ledger · component level
Location: src/diwan/__init__.py:Ledger.settle
Observed: Two adjacent same-typed positional parameters with distinct billing semantics.
Expected: Token counts supplied by keyword or as a named usage record so input/output cannot be swapped silently; docstring states the units and ordering.
Evidence: Signature `settle(self, request, receipt, actual_route, input_tokens, output_tokens, reported_cost=...)`; callers in tests/diwan/test_ledger_max_output_units.py pass `(rid, rid, PRIMARY, 10, 257)` and `(rid, rid, PRIMARY, 10, 256)` — same shape, only the numbers differ.
Suggested change: Make `input_tokens` and `output_tokens` keyword-only (or accept a single `usage` mapping/record with `input`/`output` keys) and update the callers and tests.
Impact: low · Effort: s · Confidence: low
Check/sensor: tests/diwan/test_ledger_max_output_units.py (boundary at 10/256) and test_ledger_max_input_units.py
Affected paths: src/diwan/__init__.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

`settle(request, receipt, actual_route, input_tokens, output_tokens)` takes two adjacent same-typed integer token counts positionally (and a later `reported_cost` keyword). A transposition of input/output tokens is not prevented by the signature, nor by any assertion, yet both operands are separately compared against booked maxima (`input_tokens > q["max_input"]`, `output_tokens > q["max_output"]`) and separately priced. Tests call it positionally (`settle(rid, rid, PRIMARY, 10, 257)`). Making the usage operands keyword-only, or a small `Usage(input, output)` record, removes an easy-to-make silent mis-billing error.
Finding key: ledger-settle-token-transposition
