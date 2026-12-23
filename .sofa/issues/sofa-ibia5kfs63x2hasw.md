---
schema: 1
id: sofa-ibia5kfs63x2hasw
title: verify-done records sensor matches any *records= keyword and truncates nested
  calls
type: chore
created: '2026-12-21T06:54:06Z'
author: sofa
source: null
external_ref: sofa:quality-review:b2a2e5ea6f8cf2fd34562688230983ca
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-error-handling · component delivery · function level
Location: tests/sofa/test_delivery_records_guards.py:VerifyDoneForwardsRecords.test_verify_done_forwards_stored_records_to_check_verification
Observed: `criterion_records=records` (the forbidden keyword) satisfies the case, and a correct nested call is captured as `out, criteria(m["done_criteria""` and rejected by the same case.
Expected: The sensor asserts the exact three-argument call string, so only the contract-carrying call passes and only its removal fails.
Evidence: `calls = re.findall(r"check_verification\(([^)]*)\)", block)` then `self.assertTrue(any("records=" in call for call in calls), ...)`; the module docstring of tests/sofa/test_delivery_records.py states the gate call "must carry the records as its own argument and never match by accident inside ``criterion_records=records``" and pins `assertIn("check_verification(out, defined, records=records)", block)`.
Suggested change: Replace the findall/any proxy with the exact needle used by test_delivery_records.py (`assertIn("check_verification(out, defined, records=records)", block)`) plus a negative assertion that `criterion_records=records` never appears in the branch.
Impact: medium · Effort: s · Confidence: high
Check/sensor: Swap `records=records` for `criterion_records=records` in the verify-done branch and run `python -m unittest tests.sofa.test_delivery_records_guards -v`; the case must go red (today it stays green).
Affected paths: tests/sofa/test_delivery_records_guards.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The belt-and-braces sensor for c7 does not observe the promised contract. Its regex stops at the first closing paren, so the correct three-argument call `check_verification(out, defined, records=records)` is captured truncated (the nested `criteria(...)` breaks it) and the case can fail spuriously; worse, `any("records=" in call ...)` accepts `criterion_records=records`, which the sibling file documents as exactly the wrong keyword that must fail. The sensor therefore both false-passes a real regression of the gate and false-fails a correct implementation.
Finding key: verify-done-records-sensor-regex
