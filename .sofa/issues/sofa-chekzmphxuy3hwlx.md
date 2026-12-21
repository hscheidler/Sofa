---
schema: 1
id: sofa-chekzmphxuy3hwlx
title: Verify-done records guard accepts the wrong keyword and misses the real call
type: chore
created: '2026-12-21T06:31:36Z'
author: sofa
source: null
external_ref: sofa:quality-review:d19418912d507d5f55ef011789eee9e5
links:
- type: duplicates
  target: sofa-ibia5kfs63x2hasw
attachments: []
---

Work class: refactoring
Quality review: daily · review-behavior · component delivery · component level
Location: tests/sofa/test_delivery_records_guards.py:VerifyDoneForwardsRecords.test_verify_done_forwards_stored_records_to_check_verification
Observed: A wrong keyword or a differently shaped correct call can pass; the guard does not pin the exact three-argument gate call or its behavior.
Expected: The guard should assert the exact `records=records` argument, or better, execute verify-done and observe correct/park routing.
Evidence: The file contains `calls = re.findall(r"check_verification\(([^)]*)\)", block)` and `any("records=" in call for call in calls)`. The recorded observation states this accepts `criterion_records=records` and truncates a correct nested call at the first `)`.
Suggested change: Replace the regex/substring check with an exact AST/text assertion for `check_verification(out, defined, records=records)`, and add a behavioral verify-done case that fails when records are not forwarded.
Impact: high · Effort: s · Confidence: high
Check/sensor: Mutate the call in Delivery._advance to `check_verification(out, defined, criterion_records=records)` and run `python -m unittest tests.sofa.test_delivery_records_guards.VerifyDoneForwardsRecords`; it should fail but currently passes.
Affected paths: tests/sofa/test_delivery_records_guards.py, src/sofa/delivery.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The guard uses a regex that stops at the first `)` and checks only for substring `records=`. It will pass a `criterion_records=records` call, the exact wrong wiring, and can truncate a correct nested `check_verification(out, criteria(m["done_criteria"]), records=records)` call. This makes the sensor unreliable for the promised records forwarding.
Finding key: verify-records-regex-guard
