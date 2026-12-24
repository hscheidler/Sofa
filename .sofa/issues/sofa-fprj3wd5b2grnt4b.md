---
schema: 1
id: sofa-fprj3wd5b2grnt4b
title: Replace single-letter delivery-state locals with names that state the domain
  role
type: chore
created: '2026-12-21T06:52:38Z'
author: sofa
source: null
external_ref: sofa:quality-review:c4f0d1c2e02a6f7200a5279348bd5411
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-readability · component delivery · file level
Location: src/sofa/delivery.py:Delivery._claim, _advance, model, correct, accept
Observed: Domain values are carried in one-letter locals throughout the largest methods, widening the mental mapping a reader must keep.
Expected: Locals named for their role, so a branch can be read without a legend.
Evidence: `m` is task["metadata"]["sofa"], `d` is m["delivery"], `b` is the step bundle, `p` is the policy; e.g. `p = self.bundles["implement"]["policy"]; risk = p["risk"][m["assessment"]["change_risk"]]`. Reviewer rows, findings and guards appear as `r`, `f`, `g` in the same methods.
Suggested change: Rename m/d/b/p/r/f/g to task_meta, delivery, bundle, policy, report, finding, guard (or the more specific name each site uses) in the methods that use them.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: Manual walkthrough of one branch, e.g. the implement and check-build branches of _advance, after renaming; existing behaviour tests (python -m unittest tests.sofa.test_delivery tests.sofa.test_delivery_records) confirm no semantic drift
Affected paths: src/sofa/delivery.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

In _claim, _advance, model, correct and accept the nested delivery state is navigated through `m`, `d`, `b`, `p`, `r`, `f`, `g`. A reader has to hold the meaning of every letter while following a branch, and expressions such as `p["risk"][m["assessment"]["change_risk"]]` cannot be read without reconstructing that mapping. Naming the same values task_meta/delivery/bundle/policy/report/finding/guard (or wrapping the nested dict in a tiny accessor) makes the control flow legible.
Finding key: delivery-mysterious-locals
