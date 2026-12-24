---
schema: 1
id: sofa-3xpdvjf3mkb5ewqj
title: Delivery-mode normalizer keys on a bundle flag the bundle producer never sets
type: chore
created: '2026-12-20T04:15:57Z'
author: sofa
source: null
external_ref: sofa:quality-review:acc1bdc85d5c06bc42f81b3f319d7b0c
links:
- type: duplicates
  target: sofa-z2srvacy4ffd4lol
attachments: []
---

Work class: refactoring
Quality review: daily · review-behavior · component runner · component level
Location: src/sofa/runner.py:result (delivery branch) vs bundle_for_step / dispatch candidate projection
Observed: The delivery validators are gated on an out-of-band key that the documented producer never emits; the contract is invisible from the bundle's own shape.
Expected: The step's process/step determines delivery mode at exactly one site; `result`, `bundle_for_step` and `dispatch` agree on that discriminator.
Evidence: `if bundle.get("delivery"): return _delivery_result(value, step)`; `bundle_for_step` returns `{... **({...} if delivery else {}) ...}` with no `"delivery"` key; dispatch projects candidates with an explicit key list (`queue, step, process, next, version, skill, ...`) that omits `delivery`.
Impact: high · Effort: m · Confidence: medium
Check/sensor: Test that `freeze(..., process="implement", step="implement")`-shaped bundle makes `result` route through `_delivery_result` (a malformed `edits` list raises), and a static check that `"delivery"` is set where the bundle is built.
Affected paths: src/sofa/runner.py, tests/sofa/test_runner.py
Heatmap context: component score 0.0 (status provisional, coverage 0.0737)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

`result` dispatches to `_delivery_result` on `bundle.get("delivery")`, but `bundle_for_step` computes delivery as a local boolean, only conditionally spreads delivery-only extras, and never puts a `delivery` key in the returned dict; `dispatch`'s candidate projection also omits it. If no external caller sets the key, a delivery step's nested-shape validation (edits/drive_by/guards/criteria) and the adversarial-review LGTM/reject checks never run, so a model's malformed edits list reaches the applier instead of being re-asked. Verify and unify one mode discriminator.
Finding key: runner-delivery-key-mismatch
