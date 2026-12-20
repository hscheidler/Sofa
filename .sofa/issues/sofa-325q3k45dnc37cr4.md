---
schema: 1
id: sofa-325q3k45dnc37cr4
title: Decompose dispatch's 17-parameter orchestration into request/phases
type: chore
created: '2026-12-20T04:18:24Z'
author: sofa
source: null
external_ref: sofa:quality-review:5dfc744b76596e1267b77a777fee6fea
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-component-design · component runner · component level
Location: src/sofa/runner.py:dispatch
Observed: The coordinator is hard to call and test, and each phase's preconditions are interleaved in one body.
Expected: A typed DispatchRequest and separate phases (validate/select, claim, admit, provision workspace, build context) with narrow collaborators.
Evidence: Signature: `dispatch(ledger, store, traces, gateway, bundle, *, routes, output_cap, checkout, state, transport, observations=None, owned=None, record=None, step_log=None, research=False, reopen_store=None, classifier_slot=None)`. tests/sofa/test_runner_tree_wiring.py must patch five collaborators to reach it.
Suggested change: Extract a DispatchRequest dataclass and phase methods; pass request object plus explicit collaborators.
Impact: high · Effort: l · Confidence: high
Check/sensor: `python -m unittest tests.sofa.test_runner_tree_wiring tests.sofa.test_runner` after extraction; add a test constructing DispatchRequest without 17 positional/keyword arguments.
Affected paths: src/sofa/runner.py, tests/sofa/test_runner_tree_wiring.py
Heatmap context: component score 0.0 (status provisional, coverage 0.0737)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

dispatch mixes input validation, capacity probing, queue selection, claim rechecks, ledger admission, planning context, route health, worktree creation, research suppliers, memory, and classifier metadata in one long function with 17 parameters.
Finding key: runner-dispatch-params
