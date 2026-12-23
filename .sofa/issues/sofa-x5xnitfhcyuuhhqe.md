---
schema: 1
id: sofa-x5xnitfhcyuuhhqe
title: Pin checked_output tree forwarding without a signature-adaptive test double
type: chore
created: '2026-12-20T05:40:43Z'
author: sofa
source: null
external_ref: sofa:quality-review:c4b173cce86689c93a032d6ca0a72155
links:
- type: duplicates
  target: sofa-usvkxqkbfj6en7ny
attachments: []
---

Work class: refactoring
Quality review: daily · review-test-evidence · component runner · component level
Location: src/sofa/runner.py:_tree_checked_output
Observed: Behaviour of the gate is established only by a double whose signature is chosen by the test; the real provider's contract and the TypeError/4-arg fallback are untested in the reviewed evidence.
Expected: A test against the real planning.checked_output (or against a double whose signature is declared explicitly, plus a second double without the keyword) proving the tree is forwarded and used, and that a non-forwarding provider degrades to a named, re-askable failure rather than silently unarmed gating.
Evidence: `forwards = "tree" in parameters or any(parameter.kind is inspect.Parameter.VAR_KEYWORD for parameter in parameters.values())` with the docstring 'planning.checked_output is outside this change's permitted files, so whether it declares `tree` is not established here: an undeclared keyword raises TypeError, which is not the ValueError the corrective loop re-asks'; observation for tests/sofa/test_runner_tree_wiring.py lists sofa.planning.checked_output among the five patched seams.
Suggested change: Pin planning.checked_output's signature once (make the plan-the-snapshot keyword explicit) and test both shapes against declared doubles, replacing the runtime inspect.signature adaptation with a single call shape.
Impact: high · Effort: m · Confidence: medium
Check/sensor: New tests: test_checked_output_receives_snapshot_tree (patched double declares `tree` as a real parameter and asserts the value passed is the mounted snapshot) and test_checked_output_without_tree_keyword_is_still_called (double declaring four positional parameters) — run with `python -m unittest tests.sofa.test_runner_tree_wiring`.
Affected paths: src/sofa/runner.py, tests/sofa/test_runner_tree_wiring.py
Heatmap context: component score 0.0 (status provisional, coverage 0.0737)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Behaviour of the gate is established only by a double whose signature is chosen by the test; the real provider's contract and the TypeError/4-arg fallback are untested in the reviewed evidence.
Finding key: tree-forward-double
