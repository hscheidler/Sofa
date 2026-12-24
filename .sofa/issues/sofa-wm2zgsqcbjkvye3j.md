---
schema: 1
id: sofa-wm2zgsqcbjkvye3j
title: Model reply fields are accepted in three shapes with normalisation left to
  each caller
type: chore
created: '2026-12-21T06:43:17Z'
author: sofa
source: null
external_ref: sofa:quality-review:6da73cf788c05aac040e1ea0a2fe6820
links:
- type: duplicates
  target: sofa-xcfidnlzjjbhckxy
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-contract · component delivery · component level
Location: src/sofa/delivery.py:optional_edits, parse_scope_expansion
Observed: Shape tolerance and error behaviour vary by call site for the same model field, so a change to the accepted vocabulary has to be applied per caller and can be forgotten.
Expected: A single documented parser (field name, accepted shapes, refusal message) that every reader of the reply uses, so an unexpected shape is refused identically everywhere.
Evidence: Both helpers accept three shapes for one model field — None, a string whose lowered form is in `_NOT_NEEDED`, or a list — and normalise to a list by convention; the guards path instead calls `seq(out["guards"], ...)` on the raw reply value, so the same malformed reply produces a different refusal depending on which entry point handled it.
Suggested change: Replace optional_edits/parse_scope_expansion and the raw seq()/list() sites with one parse_list(reply, field, allow_not_needed=True) helper that refuses any other shape with a named error, and route every reply field through it.
Impact: medium · Effort: s · Confidence: medium
Check/sensor: Parameterised test feeding None, "not needed", [], [..] and a dict/int to each reply-field parser and to the guards path, asserting identical accept/refuse behaviour; python -m unittest tests.sofa.test_delivery.
Affected paths: src/sofa/delivery.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

optional_edits and parse_scope_expansion accept None, a 'not needed' string, or a list for one reply field and return a list only by convention, while other call sites pass raw reply values (seq(out["guards"], ...)) and therefore get different error behaviour. A caller cannot tell from the signature what shapes are legal or what a refusal looks like. Expected: one boundary parser per reply field returning a typed list and refusing any other shape with a named error; every consumer uses it.
Finding key: reply-shape-normalisation-spread
