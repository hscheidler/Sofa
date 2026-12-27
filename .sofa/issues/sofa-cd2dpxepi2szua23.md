---
schema: 1
id: sofa-cd2dpxepi2szua23
title: Make verification guard tests behavioral instead of source/signature-conditional
type: chore
created: '2026-12-25T06:44:01Z'
author: sofa
source: null
external_ref: sofa:quality-review:429f751f13869d311da924767dcdb904
links:
- type: duplicates
  target: sofa-sbdqeza5zkjh56tm
attachments: []
---

Work class: refactoring
Quality review: daily · review-readability · component delivery · file level
Location: tests/sofa/test_delivery_records.py:ACCEPTS_RECORDS
Observed: The tests pin implementation shape, not the observable contract; missing features can still pass and harmless refactors can break guards.
Expected: Behavioral tests call the public delivery APIs with explicit inputs and assert results/refusals or observed collaborator calls; no signature-based feature gates or source-count assertions.
Evidence: `ACCEPTS_RECORDS = "records" in inspect.signature(check_verification).parameters` gates VerifyRecords and selects pre-change assertions when absent. `SharedBlobTextHelperGuard` asserts exactly one source occurrence of the cat-file literal; `test_delivery_records.py` regexes `Delivery._advance` source; `_candidate_checks_has_new_contract()` reflects over another module and skips the strongest assertion when its shape changes.
Suggested change: Replace `ACCEPTS_RECORDS` fallbacks with direct tests of the single supported API; assert cat-file behavior through mocked calls; move source-regex checks to behavioral tests of the exposed advance/verification behavior; remove reflection-based feature detection.
Impact: medium · Effort: m · Confidence: high
Check/sensor: Run `python -m unittest tests.sofa.test_delivery_records tests.sofa.test_delivery_blob_helper_guard tests.sofa.test_delivery_accept_replay`; inspect tests so they do not branch on `inspect.signature` or assert source-string counts.
Affected paths: tests/sofa/test_delivery_records.py, tests/sofa/test_delivery_blob_helper_guard.py, tests/sofa/test_delivery_accept_replay.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

Several delivery guards inspect source text or choose assertions based on runtime signature detection. They can pass while the promised behavior is absent and can fail on harmless renames or comments.
Finding key: behavioral-delivery-guards
