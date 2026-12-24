---
schema: 1
id: sofa-hgu4islmdy6ubwlm
title: Stop deriving schedule test expectation from the served profile
type: chore
created: '2026-12-23T10:26:35Z'
author: sofa
source: null
external_ref: sofa:quality-review:a7ed38b06ae87a6d87bae2254ce77cc5
links:
- type: duplicates
  target: sofa-yxssa57nt7axqomw
attachments: []
---

Work class: refactoring
Quality review: daily · review-behavior · component quality · component level
Location: tests/sofa/test_quality_schedule.py:test_planning_order_still_equals_the_served_reversal
Observed: Expected planning order is recomputed from the served profile with branch conditions, rather than pinned to an independent expected sequence; profile graph or mechanism changes can be absorbed into the expected value.
Expected: The test compares the served order against a fixed, independently specified expected order or fixture so changes to process graphs or scheduling declarations fail visibly.
Evidence: `emitted` is constructed from `by_name[process_name]["graph"]` using the same `profile`, with conditionals such as `if process_name == "internal-defect" and step == "reproduce": continue` and `if process_name == "self-improvement" and profile["steps"][step].get("mechanism") != "compute": continue`, then compared with `profile["scheduling"]["planning_order"]`.
Suggested change: Replace conditional generation from the loaded profile with a literal tuple of expected `process.step` entries in the desired served order and compare directly.
Impact: medium · Effort: s · Confidence: medium
Check/sensor: Mutate a process graph or `scheduling.planning_order` in config/process/process.sofa.yaml and confirm the test fails; run `python -m unittest tests.sofa.test_quality_schedule`.
Affected paths: tests/sofa/test_quality_schedule.py, config/process/process.sofa.yaml
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The planning-order test builds its expected sequence by walking the same loaded profile with the same conditional exclusions used by the served schedule. A change to process graphs, mechanisms, or scheduling can adapt the expected value and keep the test passing instead of exposing the change.
Finding key: schedule-test-circular-expectation
