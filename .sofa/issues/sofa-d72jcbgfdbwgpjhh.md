---
schema: 1
id: sofa-d72jcbgfdbwgpjhh
title: Make runner tree-wiring fixtures explicit and isolate slow external dependencies
type: chore
created: '2026-12-20T05:42:29Z'
author: sofa
source: null
external_ref: sofa:quality-review:4411d28bc48904dd3ea914aa8454c971
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-test-evidence · component runner · component level
Location: tests/sofa/test_runner_tree_wiring.py:DispatchTreeGuard.dispatch_once and module-level payloads
Observed: dispatch_once runs real git init/config/add/commit, creates a real sqlite Ledger and research snapshot per test; PIN/ITEM/BUNDLE/CONTEXT/ANSWER/TEXT are module-level mutable dictionaries shared across classes; several methods use bare asserts or exact full-payload tuples; numeric fixture literals are unexplained.
Expected: An explicit fixture builder or setUp creates isolated copies per test, declares external dependencies, and uses assertion messages plus targeted assertions for the forwarding contract.
Evidence: test-structure observations: slow test candidate, general fixture, mystery guest, assertion roulette and magic number test at tests/sofa/test_runner_tree_wiring.py:DispatchTreeGuard.dispatch_once and TreeWiringGuard/DispatchTreeGuard test methods; test-reliability observations: test-order dependence at module-level fixtures, sensitive equality in test_validate_step_forwards_the_tree_to_checked_output, missing assertion in test_dispatch_validates_the_answer_against_the_mounted_tree.
Suggested change: Replace module globals with per-test copy/factory fixtures, declare git/sqlite prerequisites, add assertion messages, and assert only the tree-forwarding fields.
Impact: medium · Effort: m · Confidence: high
Check/sensor: python -m unittest tests.sofa.test_runner_tree_wiring -v
Affected paths: tests/sofa/test_runner_tree_wiring.py
Heatmap context: component score 0.0 (status provisional, coverage 0.0737)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The tree-wiring suite hides real git/sqlite/research dependencies behind a shared slow fixture and mutable module-level payloads, with bare assertions and over-broad tuple equality checks.
Finding key: runner-tree-wiring-fixture-isolation
