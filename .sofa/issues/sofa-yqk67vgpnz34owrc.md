---
schema: 1
id: sofa-yqk67vgpnz34owrc
title: Deflake concurrent ledger admission tests and avoid conditional exception assertions
type: chore
created: '2026-12-20T05:42:46Z'
author: sofa
source: null
external_ref: sofa:quality-review:1a7dab8d25937c38304e87fd1b3a6aa8
links:
- type: blocks
  target: sofa-6rmarerduwypswju
attachments: []
---

Work class: refactoring
Quality review: daily · review-test-evidence · component runner · component level
Location: tests/sofa/test_runner.py:AccountingTests.test_strata_contention_and_independent_counters and test_pool_admission_excludes_same_model_same_issue_and_non_pool_runs
Observed: Two ThreadPoolExecutor tests race separate Ledger connections against one SQLite file; helper offer catches Refused manually and asserts conditionally; AccountingTests also uses exact full-object equality on normalized answers.
Expected: Deterministic concurrency fixtures synchronize admission order, use structured assertRaises or explicit outcome assertions, and compare normalized answer fields rather than the entire dict.
Evidence: test-reliability observations: flaky test, conditional test logic and manual exception handling at AccountingTests.test_strata_contention_and_independent_counters and test_pool_admission_excludes_same_model_same_issue_and_non_pool_runs; sensitive equality at AccountingTests.test_structured_output_required and test_reporting_blocks_accept_extra_fields_and_blank_free_text.
Suggested change: Use deterministic admission setup or explicit barriers, assert refusal text with structured raises, and assert targeted normalized fields.
Impact: medium · Effort: m · Confidence: high
Check/sensor: python -m unittest tests.sofa.test_runner.AccountingTests
Affected paths: tests/sofa/test_runner.py
Heatmap context: component score 0.0 (status provisional, coverage 0.0737)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Concurrent ledger tests rely on thread scheduling and SQLite locking while asserting through conditional exception branches and whole-object equality, making failures nondeterministic or opaque.
Finding key: runner-ledger-tests-flaky-assertions
