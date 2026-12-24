---
schema: 1
id: sofa-b3d4rmvt6q2s2lr2
title: retire_local_attempt combines transcript parsing, classification policy and
  multi-transaction writes
type: chore
created: '2026-12-24T06:33:00Z'
author: sofa
source: null
external_ref: sofa:quality-review:3b7cb47891d2de5382f1186fb582961f
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-readability · component ledger · file level
Location: src/diwan/__init__.py:Ledger.retire_local_attempt
Observed: A six-parameter ledger method re-implements sofa.failure's ordering rule and manufactures error_class values from transcript text.
Expected: Failure-text classification stays in sofa.failure; the ledger method only validates, calls a classifier, and persists the outcome in one transaction.
Evidence: Single method combines transcript discovery, two separate write transactions, pin/ownership/state validation, pending-request reconciliation, error cleaning/classification, run update, conditional pool unpause, and event emission.
Suggested change: Extract `_failure_detail(...)` that calls sofa.failure (injected or imported at module scope), and reduce retire_local_attempt to guard checks plus a single transaction.
Impact: medium · Effort: m · Confidence: high
Check/sensor: tests/sofa/test_ledger_wedge_sweep.py plus tests/sofa/test_runner.py failure-classification cases
Affected paths: src/diwan/__init__.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

`Ledger.retire_local_attempt` performs transcript discovery, two write transactions, pin/ownership/state validation, pending-request reconciliation, error cleaning and classification via a function-local `from sofa.failure import ...`, run update, conditional pool unpause and event emission, taking six parameters. This mixes failure-text policy owned by sofa.failure with ledger storage and makes the method hard to follow and to test. Split into validation, failure-detail computation (delegating to sofa.failure), and a single persistence step.
Finding key: ledger-retire-local-attempt-long
