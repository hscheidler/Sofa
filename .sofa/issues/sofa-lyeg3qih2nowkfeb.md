---
schema: 1
id: sofa-lyeg3qih2nowkfeb
title: Move provider/workflow policy constants out of the storage module
type: chore
created: '2026-12-24T06:08:04Z'
author: sofa
source: null
external_ref: sofa:quality-review:e7d301e6932fafd8b2586af2c741ccca
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-component-design · component ledger · component level
Location: src/diwan/__init__.py:INDEPENDENT / PROJECT_ACTOR / classifier_pin / project_flat_rate_pin / Ledger.retire_local_attempt
Observed: Storage module hard-codes orchestration policy and failure-text ordering, and hides its upward edge with a local import; the ledger cannot be tested or reused without the sofa policy modules.
Expected: A policy module owns step-name sets, actor identity, provider/zero-rate classification and failure-text classification; the ledger accepts those rules as parameters or imports them from a lower-level shared module, with no function-local imports to hide a cycle.
Evidence: Smells recorded: 'insufficient modularization' — step names ('define-done','protect-tests','verify-done','verify-quality','adversarial-review'), the 'sofa-project-controller' actor, 'strata'/'openrouter' provider rules and ':free' suffix checks, and pin JSON shape assumptions live in the ledger rather than with the policy owner; 'unstable dependency' — function-local `from sofa.failure import classify, clean, read_worker_error` inside retire_local_attempt, whose own comment says the deferred lookup 'keeps the failure contract out of the ledger's import graph'; 'feature envy' — retire_local_attempt opens the pin's step_log transcript and applies the ordering rule 'caller's explicit error, else worker's last error line, else row error, else interrupted' and manufactures error_class values rather than calling the failure module.
Suggested change: Move INDEPENDENT/PROJECT_ACTOR/provider-rule predicates into a policy module (or pass the classifier predicate into admit), and move the transcript-ordering/error-classification logic into sofa.failure, leaving retire_local_attempt to call one injected function.
Impact: medium · Effort: l · Confidence: medium
Check/sensor: Test that importing diwan does not import sofa and that admit/retire behaviour can be exercised with an injected policy/failure classifier (replace sofa.failure in tests/sofa/test_ledger_wedge_sweep.py without monkeypatching inside a ledger method).
Affected paths: src/diwan/__init__.py, src/sofa/failure.py, tests/sofa/test_ledger_wedge_sweep.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Step names, the project-controller actor, provider rules and ':free' model-suffix checks are embedded in the ledger module, and retire_local_attempt defers an import of sofa.failure to hide an upward dependency. A policy change (a new step, provider rule or failure classification) therefore edits the storage layer and the ledger depends on policy owners both statically and lazily.
Finding key: ledger-policy-out-of-storage
