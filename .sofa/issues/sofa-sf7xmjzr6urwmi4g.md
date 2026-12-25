---
schema: 1
id: sofa-sf7xmjzr6urwmi4g
title: Make persisted criterion-records and artifact-boundary tests unconditional
type: chore
created: '2026-12-25T06:20:59Z'
author: sofa
source: null
external_ref: sofa:quality-review:a501433f71de3f8ce1ff68f08a2f908a
links:
- type: duplicates
  target: sofa-tkz252yeykbckwbp
attachments: []
---

Work class: refactoring
Quality review: daily · review-data-durability · component delivery · class level
Location: tests/sofa/test_delivery_accept_replay.py:_candidate_checks_has_new_contract and tests/sofa/test_delivery_records.py:ACCEPTS_RECORDS
Observed: The tests intended to pin persistence/verification compatibility depend on introspection of the implementation and can pass by not exercising the contract they name.
Expected: Tests assert the current contract unconditionally; if both old and new formats must be supported, each version is an explicit test fixture rather than an automatic fallback based on reflection.
Evidence: _candidate_checks_has_new_contract enumerates dir(candidate_checks) with a hard-coded base-name set before the stronger source assertion runs; VerifyRecords sets ACCEPTS_RECORDS from inspect.signature and has else branches that assert the legacy result when records is absent.
Suggested change: Delete the runtime feature detection and reflective contract detection. Pin the expected check_verification signature and delivery artifact boundary directly, and add explicit versioned fixtures only when supporting more than one persisted/API format is a real requirement.
Impact: medium · Effort: s · Confidence: high
Check/sensor: Temporarily remove the records parameter from check_verification and the new candidate_checks API; the named tests must fail. Run python -m unittest tests.sofa.test_delivery_accept_replay tests.sofa.test_delivery_records
Affected paths: tests/sofa/test_delivery_accept_replay.py, tests/sofa/test_delivery_records.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

Several guards self-disable or assert the old behavior when a runtime feature probe fails. _candidate_checks_has_new_contract reflects over another module's names before asserting the artifact boundary, and VerifyRecords gates its assertions on whether check_verification currently accepts a records parameter, asserting the pre-change behavior when it does not. A regression that removes the durable criterion_records contract can therefore keep CI green.
Finding key: contract-tests-self-disable
