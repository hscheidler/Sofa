---
schema: 1
id: sofa-rx4pykxm3rbxxcwo
title: Exercise delivery validation branches through a producer-built bundle
type: chore
created: '2026-12-20T05:40:21Z'
author: sofa
source: null
external_ref: sofa:quality-review:fb5afe369262c0f6bdd6a652134958b4
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-test-evidence · component runner · component level
Location: src/sofa/runner.py:result / src/sofa/runner.py:bundle_for_step
Observed: Two independent mode tests (a local boolean in the producer, an out-of-band dict key in the consumer) can disagree; the safety-relevant _delivery_result branches have no test that reaches them through a producer-built bundle.
Expected: Delivery mode is a single property set once by the bundle producer, and a test on a producer-built bundle proves the delivery normalizer is reached (and that a malformed edits array or an unsupported reject/LGTM combination fails).
Evidence: result(): `if bundle.get("delivery"): return _delivery_result(value, step)`; bundle_for_step returns `{"step": ..., ..., **({...delivery facets...} if delivery else {})}` with no "delivery" key, while validate_step dispatches on `bundle["step"] != "separate-defects"` and bundle_for_step computes `delivery = process in ("implement", "validate-and-merge") or (process, step) == ("internal-defect", "reproduce")` only as a local.
Suggested change: Set `"delivery": delivery` in bundle_for_step's return (or dispatch on `bundle["step"] in EDIT_SURFACE`/process) and add a test that exercises result()/validate_step() with a bundle produced by freeze for a delivery process, covering a malformed edits array, an empty-string edit member, a drive_by shape violation, and the reject-without-blocking-finding rule.
Impact: high · Effort: s · Confidence: medium
Check/sensor: `grep -n '"delivery"' src/sofa/runner.py` to confirm no producer sets it; new test test_delivery_bundle_reaches_delivery_normalizer: build via freeze(..., process="implement", step="implement") then assert result('{"edits": ["garbage"]}', bundle) raises ValueError naming edits, and for adversarial-review assert reject with no blocking finding raises ValueError.
Affected paths: src/sofa/runner.py, tests/sofa/test_runner.py
Heatmap context: component score 0.0 (status provisional, coverage 0.0737)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Two independent mode tests (a local boolean in the producer, an out-of-band dict key in the consumer) can disagree; the safety-relevant _delivery_result branches have no test that reaches them through a producer-built bundle.
Finding key: delivery-gate-untested
