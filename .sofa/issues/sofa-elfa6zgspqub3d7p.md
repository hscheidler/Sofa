---
schema: 1
id: sofa-elfa6zgspqub3d7p
title: Step dispatch is string-scattered and silently defaults unknown steps to implement
type: chore
created: '2026-12-21T06:32:43Z'
author: sofa
source: null
external_ref: sofa:quality-review:7a6ca246fda5184b0494b026f87f8130
links:
- type: duplicates
  target: sofa-p3pfcexwfr32si7w
attachments: []
---

Work class: refactoring
Quality review: daily · review-behavior · component delivery · component level
Location: src/sofa/delivery.py:freeze_delivery, Delivery._advance, DELIVERY_CONTRACTS
Observed: Behavior is selected by repeated string equality and unknown steps default to implement.
Expected: One explicit step-to-process/dispatch mapping, with an unknown step refused by name.
Evidence: Recorded observation: freeze_delivery uses `process=("validate-and-merge" if step in ("adversarial-review", "merge-conflict", "risk-audit") else "internal-defect" if step == "reproduce" else "implement")`; _advance has `if step == "related-tasks"`, `elif step == "protect-tests"`, `elif step == "implement"`; the same vocabulary is in DELIVERY_CONTRACTS.
Suggested change: Replace the scattered conditionals with one step-to-process mapping and one dispatch table, and raise Refused on an unmapped step.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: Call freeze_delivery with an unknown step like "not-a-step" and assert Refused; currently it returns "implement". Run after adding the map.
Affected paths: src/sofa/delivery.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

freeze_delivery maps a step to a process with nested conditionals and falls back to "implement" for any step not in the two explicit sets. _advance separately branches on step names, and DELIVERY_CONTRACTS is another copy of the vocabulary. A new or misspelled step is silently mis-routed instead of refused.
Finding key: step-dispatch-default
