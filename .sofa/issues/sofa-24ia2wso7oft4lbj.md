---
schema: 1
id: sofa-24ia2wso7oft4lbj
title: Replace conditional and source-text delivery guards with behavior-based tests
type: chore
created: '2026-12-25T06:12:49Z'
author: sofa
source: null
external_ref: sofa:quality-review:bb0f93a7b20a82d23f4d4addd3cd53c5
links:
- type: duplicates
  target: sofa-sbdqeza5zkjh56tm
attachments: []
---

Work class: refactoring
Quality review: daily · review-component-design · component delivery · component level
Location: tests/sofa/test_delivery_records.py:ACCEPTS_RECORDS; tests/sofa/test_delivery_accept_replay.py:_candidate_checks_has_new_contract; tests/sofa/test_delivery_blob_helper_guard.py:test_blob_text_is_the_single_cat_file_recipe
Observed: A test can pass when the required contract is absent, and a source/comment change can fail a test with no behavioral regression.
Expected: Each guard should fail unconditionally when its public behavior regresses: use real temporary repositories or explicit fakes and assert observable outcomes. Keep any implementation-layout guard separate and clearly secondary.
Evidence: `ACCEPTS_RECORDS = "records" in inspect.signature(check_verification).parameters` gates four VerifyRecords cases, with an `else` branch asserting the pre-change behavior. `_candidate_checks_has_new_contract()` discovers module callables by name and conditionally runs the strongest part of the replay test. `test_blob_text_is_the_single_cat_file_recipe` asserts `source.count('"cat-file"') == 1`. Other guards assert regexes over `inspect.getsource(Delivery._advance)` rather than driving behavior.
Suggested change: Delete runtime feature-detection branches and source-text assertions; express each contract through public API calls and observable results, using shared fakes or small repositories only where needed.
Impact: high · Effort: m · Confidence: high
Check/sensor: Run `python -m unittest tests.sofa.test_delivery_records tests.sofa.test_delivery_accept_replay tests.sofa.test_delivery_blob_helper_guard`; then remove or mutate the corresponding public contract and verify the named test fails without relying on signature detection or source-text matching.
Affected paths: tests/sofa/test_delivery_records.py, tests/sofa/test_delivery_accept_replay.py, tests/sofa/test_delivery_blob_helper_guard.py, tests/sofa/test_delivery_records_guards.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

Several delivery guards either conditionally assert the old behavior when a contract is missing or assert on implementation source text. This can leave regressions green or make harmless refactors fail. The tests are supposed to pin safety contracts but currently depend on runtime signature introspection, module-local callable discovery, and literal/source-string counts.
Finding key: delivery-conditional-source-tests
