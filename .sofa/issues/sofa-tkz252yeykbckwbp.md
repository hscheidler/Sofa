---
schema: 1
id: sofa-tkz252yeykbckwbp
title: Do not gate delivery contract tests on runtime signature or feature detection
type: chore
created: '2026-12-25T06:36:33Z'
author: sofa
source: null
external_ref: sofa:quality-review:1aaaa7fac04f2d0e1ebb89e381289a0d
links:
- type: duplicates
  target: sofa-cd2dpxepi2szua23
attachments: []
---

Work class: refactoring
Quality review: daily · review-test-evidence · component delivery · component level
Location: tests/sofa/test_delivery_records.py:VerifyRecords; tests/sofa/test_delivery_accept_replay.py:_candidate_checks_has_new_contract
Observed: When `check_verification` lacks `records`, `VerifyRecords` can pass by asserting pre-change behavior; when `candidate_checks` lacks the expected new symbols, the replay test silently omits its strongest assertion.
Expected: Contract tests should fail directly when the required parameter, accessor, or behavior is absent, and should assert the new observable outcome on every run without introspecting unrelated module surfaces.
Evidence: test_delivery_records.py defines `ACCEPTS_RECORDS = "records" in inspect.signature(check_verification).parameters` and branches so the non-records path asserts `self.assertTrue(check_verification(...))`; test_delivery_accept_replay.py defines `_candidate_checks_has_new_contract()` by subtracting a hard-coded name set from `dir(candidate_checks)` and guards the source assertions behind `if _candidate_checks_has_new_contract():`.
Suggested change: Remove the `ACCEPTS_RECORDS` and `_candidate_checks_has_new_contract` branches. Make the tests call the required API directly and assert the promised result; if compatibility with older callers is genuinely required, pin it with an explicit compatibility test rather than weakening the primary contract test.
Impact: high · Effort: s · Confidence: high
Check/sensor: Run `python -m unittest tests.sofa.test_delivery_records tests.sofa.test_delivery_accept_replay` after temporarily removing the `records` parameter from `check_verification` or removing the candidate-checks accessor; both suites must fail with a clear contract error.
Affected paths: tests/sofa/test_delivery_records.py, tests/sofa/test_delivery_accept_replay.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

Two delivery regression tests decide at runtime whether the promised contract exists and then either assert the old behavior or skip the strongest check. This means the tests can stay green on the exact regression they are meant to prevent. The tests should unconditionally require the new API/behavior so a missing contract is a hard failure rather than a silently tolerated alternate path.
Finding key: delivery-tests-feature-detect-contract
