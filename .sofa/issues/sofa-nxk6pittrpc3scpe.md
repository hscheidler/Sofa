---
schema: 1
id: sofa-nxk6pittrpc3scpe
title: check_verification's records argument is optional, so a two-argument consumer
  silently loses contradiction detection
type: chore
created: '2026-12-21T06:44:48Z'
author: sofa
source: null
external_ref: sofa:quality-review:500081c36cff58c19e6f2895bdc15164
links:
- type: blocks
  target: sofa-b4z2kjvbdq236rjb
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-consumer-fit · component delivery · component level
Location: src/sofa/delivery.py:check_verification
Observed: The safety property is opt-in per call site; consumers that pass two arguments (or a differently named keyword) compile, run, and accept a contradicted verdict, and tests cannot state one expected outcome.
Expected: A consumer cannot invoke the verification gate without supplying the executed records when executable criteria exist (required parameter, or a refusal naming the missing records), and the tests assert one outcome with no signature sniffing.
Evidence: tests/sofa/test_delivery_records.py: ACCEPTS_RECORDS = "records" in inspect.signature(check_verification).parameters is evaluated at import, and four VerifyRecords cases branch `if ACCEPTS_RECORDS: self.assertFalse(...)` / `else: self.assertTrue(check_verification(out, {"c1"}))` — the same fixture asserts opposite results depending on the shipped signature. The module docstring states the contract: 'An executed record with a nonzero exit contradicts pass and unverifiable verdicts ..., a not-run record adds no rule, and the two-argument call keeps today's result.' tests/sofa/test_delivery_records_guards.py additionally accepts any keyword ending in records= via any("records=" in call for call in calls).
Suggested change: Make records a required argument (or a separate check_verification_records(out, criteria, records) used by both delivery and implement) and refuse with a named message when records are absent for executable criteria; drop the ACCEPTS_RECORDS feature detection from the tests.
Impact: high · Effort: m · Confidence: high
Check/sensor: tests/sofa/test_delivery_records.py::VerifyRecords — after the change ACCEPTS_RECORDS disappears and a two-argument call raises TypeError/Refused; run python -m unittest tests.sofa.test_delivery_records and check the module no longer imports inspect for this.
Affected paths: src/sofa/delivery.py, tests/sofa/test_delivery_records.py, tests/sofa/test_delivery_records_guards.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The verification gate gained a records keyword that cross-checks each criterion verdict against the executed run. Calling the gate without records keeps the old behaviour: a 'pass' verdict contradicted by a nonzero-exit run is accepted. Because the parameter is optional and undocumented, a consumer cannot tell from the signature whether the cross-check happened, and the repo's own tests cope with this by feature-detecting the signature at import and flipping the expected result. A caller who omits records gets a weaker gate without any signal.
Finding key: check-verification-records-required
