---
schema: 1
id: sofa-qawd6jgf6jav3fdz
title: Pass operation/principal explicitly instead of ambient current_operation context
type: chore
created: '2026-12-25T06:55:49Z'
author: sofa
source: null
external_ref: sofa:quality-review:70227d8f41cf1f0117c27ffc61aca5f5
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-access-control · component delivery · component level
Location: src/sofa/delivery.py:Delivery.model/commit_edits/prove_guards
Observed: Security-sensitive check delegation and operation choice are ambient global state. No explicit principal/head binding is visible, and call behavior can change with context leakage or stale context.
Expected: Explicit immutable operation context passed to `Delivery`/`run_checks`; verify task/head/operation identity before executing or delegating; missing or mismatched context refuses.
Evidence: Observation records `op = current_operation.get()` inside `commit_edits`, `model`, and `prove_guards`; `candidate_checks.run_checks` uses `current_operation.get()` to choose between its own checks and `op.check(tree, revision, phase, options)` with a duck-typed options dict. The behavior is not present in any signature.
Suggested change: Introduce an explicit operation/principal binding on the Delivery context and pass it to `run_checks` and helper functions. Validate task id, head, and operation kind before any delegated check; reject absent or mismatched context rather than falling back to ambient `current_operation`.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: Add a test invoking `Delivery.model`/`run_checks` with no current operation and with a stale operation for a different task/head; assert explicit refusal rather than silent local or delegated execution. Run `python -m unittest tests.sofa.test_delivery`.
Affected paths: src/sofa/delivery.py, src/sofa/candidate_checks.py, tests/sofa/test_delivery.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

`Delivery.commit_edits`, `Delivery.model`, `prove_guards`, and the candidate check dispatch read `current_operation.get()` from ambient context. Which operation or check implementation runs, and under what authority, depends on a context variable not visible in the call signature. In background, fork, or recovery paths an unset or stale context can silently change check behavior or delegate to another operation. Bind the operation/principal to the task and assert it matches; fail closed when absent.
Finding key: delivery-ambient-operation-context
