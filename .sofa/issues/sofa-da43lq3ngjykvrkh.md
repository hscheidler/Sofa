---
schema: 1
id: sofa-da43lq3ngjykvrkh
title: Delivery regression guards assert internal source text rather than behavior
type: chore
created: '2026-12-25T06:07:55Z'
author: sofa
source: null
external_ref: sofa:quality-review:0a49698b79b110935980870f50531e29
links:
- type: duplicates
  target: sofa-sbdqeza5zkjh56tm
attachments: []
---

Work class: refactoring
Quality review: daily · review-behavior · component delivery · component level
Location: tests/sofa/test_delivery_records.py:CheckBuildRecords
Observed: The tests pin private implementation text and can pass without executing check-build, verify-done, accept, or blob retrieval; harmless extraction or reordered imports breaks them, while a broken runtime path may not.
Expected: Regression guards should run the transition or helper against a temporary repository/ledger and assert observable state, refusals, records, and review packet contents.
Evidence: CheckBuildRecords and VerifyDoneWiring inspect Delivery._advance and assert source substrings such as 'from .checks import run_criteria', regexes over call text, and source index ordering. test_delivery_records_guards.py duplicates these source sensors; test_delivery_sources.py asserts a source line in Delivery._advance; test_delivery_blob_helper_guard.py asserts source.count('"cat-file"') == 1.
Suggested change: Replace source-string assertions with end-to-end transition tests using temp git repos/ledgers and assertions on stored criterion_records, gate outcomes, review packet payloads, and blob text; keep only public API checks in guards.
Impact: medium · Effort: l · Confidence: high
Check/sensor: Extract the check-build criterion-run into a helper or add an equivalent comment containing the expected strings; behavior is unchanged, so the guards should remain green. Then delete the actual run_criteria call and confirm a behavioral test fails.
Affected paths: tests/sofa/test_delivery_records.py, tests/sofa/test_delivery_records_guards.py, tests/sofa/test_delivery_blob_helper_guard.py, tests/sofa/test_delivery_sources.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

Several delivery guard suites inspect method source and assert exact strings, ordering, and literal counts instead of driving the behavior. They are brittle to harmless refactoring and can be satisfied by comments or dead code while missing incorrect runtime behavior.
Finding key: source-text-guards
