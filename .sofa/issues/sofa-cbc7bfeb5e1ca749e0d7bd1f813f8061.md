---
schema: 1
id: sofa-cbc7bfeb5e1ca749e0d7bd1f813f8061
title: Split runner.py's unrelated responsibilities into cohesive modules
type: task
created: '2026-12-20T04:33:18Z'
author: sofa
source: null
external_ref: sofa:task:sofa-cbc7bfeb5e1ca749e0d7bd1f813f8061
links:
- type: parent-child
  target: sofa-jybknwkzdimz7k6n
- type: blocks
  target: sofa-qvdyrjnxlflhug37
- type: blocks
  target: sofa-ehhqzu5qev3eedhf
attachments: []
---

Work class: refactoring
Quality review: daily · review-component-design · component runner · component level
Location: src/sofa/runner.py:module
Observed: At least ten separable responsibility clusters share one module, so changes for different reasons collide and the module is a high-fan-out hub.
Expected: Cohesive modules for prompt/bundle policy, result/schema validation, worktree provisioning, issue tool suppliers, and dispatch orchestration, with runner.py as a thin coordinator facade.
Evidence: The module contains `freeze`/`bundle_for_step`, `worktree`, `answer_schema`, `result`/`validate_step`, `publish`, `issue_detail_suppliers`, `tracker_for`, `_remember_research`, `_prior_model_session`, and `dispatch` in one 1050-line file.
Suggested change: Extract clusters into modules and keep imports one-directional; add package-level tests per extracted module.
Impact: high · Effort: xl · Confidence: high
Check/sensor: After extraction, `wc -l src/sofa/runner.py` should drop substantially and `python -m unittest tests.sofa.test_runner tests.sofa.test_output_contract tests.sofa.test_runner_tree_wiring` must stay green.
Affected paths: src/sofa/runner.py
Heatmap context: component score 0.0 (status provisional, coverage 0.0737)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

runner.py is a 1050-line god module mixing prompt/bundle construction, worktree git provisioning, answer schemas, reply validation, publish, tool suppliers, search projection, research carry, session resume, and dispatch. Every schema, git, or budget change edits the same file and forces callers/tests to depend on it.
Finding key: runner-god-module

Pinned intake evidence: {"expected":"Cohesive modules for prompt/bundle policy, result/schema validation, worktree provisioning, issue tool suppliers, and dispatch orchestration, with runner.py as a thin coordinator facade.","location":"src/sofa/runner.py:module","observed":"At least ten separable responsibility clusters share one module, so changes for different reasons collide and the module is a high-fan-out hub.","revision":"f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933","scenario":"runner.py is a 1050-line god module mixing prompt/bundle construction, worktree git provisioning, answer schemas, reply validation, publish, tool suppliers, search projection, research carry, session resume, and dispatch. Every schema, git, or budget change edits the same file and forces callers/tests to depend on it.","sensor":"After extraction, `wc -l src/sofa/runner.py` should drop substantially and `python -m unittest tests.sofa.test_runner tests.sofa.test_output_contract tests.sofa.test_runner_tree_wiring` must stay green."}
