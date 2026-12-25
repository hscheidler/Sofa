---
schema: 1
id: sofa-lnrevn3caygpa3on
title: Reduce ambient mock fan-out in dispatch tests and pin call order
type: chore
created: '2026-12-20T05:41:07Z'
author: sofa
source: null
external_ref: sofa:quality-review:4d89c0d9524276900648f51bd4cdcbfb
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-test-evidence · component runner · component level
Location: src/sofa/runner.py:dispatch (exercised as tests/sofa/test_runner_tree_wiring.py:dispatch_once)
Observed: Collaborators are resolved as ambient module attributes at call time; a renamed module attribute or changed call order fails nothing in the suite as long as the patch targets still exist.
Expected: At least one dispatch test where the collaborators are supplied as fakes with the documented interface (claim/health/admit/step_context/checked_output), so shrinking or renaming the seam breaks a test rather than silently changing behaviour.
Evidence: Observed test setup patches five separate seams including `sofa.planning.checked_output` and `sofa.research.snapshot`, and the test cites src/sofa/runner.py:374 and `_tree_checked_output` as the sites whose omission breaks the guard.
Suggested change: Give dispatch its planning/research/gateway collaborators as parameters or one small seam object and add one test that injects fakes, keeping the existing five-patch test as a regression guard.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: New test test_dispatch_with_injected_collaborators: fake gateway recording health(route) calls, fake planning module object with step_context/checked_output, fake research snapshot; assert the recorded call sequence and that cancellation paths (ledger.cancel on missing planning input, defer_local_attempt on health failure) receive the expected reasons.
Affected paths: src/sofa/runner.py, tests/sofa/test_runner_tree_wiring.py
Heatmap context: component score 0.0 (status provisional, coverage 0.0737)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Collaborators are resolved as ambient module attributes at call time; a renamed module attribute or changed call order fails nothing in the suite as long as the patch targets still exist.
Finding key: dispatch-mock-fanout
