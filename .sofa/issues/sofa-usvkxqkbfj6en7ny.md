---
schema: 1
id: sofa-usvkxqkbfj6en7ny
title: Pin planning.checked_output's signature instead of inspect.signature sniffing
type: chore
created: '2026-12-20T04:18:50Z'
author: sofa
source: null
external_ref: sofa:quality-review:e374483a22efaac37708fe92503da85b
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-component-design · component runner · component level
Location: src/sofa/runner.py:_tree_checked_output
Observed: A runtime introspection shim hides an unpinned dependency contract and can fail research planning steps when a snapshot is mounted.
Expected: A declared checked_output signature (or an explicit adapter) that accepts tree, with a test enforcing the contract at the module boundary.
Evidence: `parameters = dict(inspect.signature(checked).parameters)`; `forwards = 'tree' in parameters or any(parameter.kind is inspect.Parameter.VAR_KEYWORD ...)`; docstring says planning.checked_output is outside the change and whether it declares tree is not established.
Suggested change: Update planning.checked_output to accept tree= and call it directly; delete the inspect-based forwarding.
Impact: medium · Effort: s · Confidence: high
Check/sensor: `python -m unittest tests.sofa.test_runner_tree_wiring tests.sofa.test_planning`; add a test calling validate_step with tree set and a checked_output double that does not accept **kwargs.
Affected paths: src/sofa/runner.py, src/sofa/planning.py
Heatmap context: component score 0.0 (status provisional, coverage 0.0737)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

_tree_checked_output probes the callee to decide whether to forward tree, because planning.checked_output's keyword support is not established. An undeclared keyword raises TypeError, which the corrective loop does not re-ask as ValueError.
Finding key: runner-checked-output-signature
