---
schema: 1
id: sofa-335f24fb98ac902bbdd23f70dacab490
title: Add planning contract and idempotent projection for findings
type: task
created: '2026-12-16T20:30:38Z'
author: sofa
source: null
external_ref: sofa:task:sofa-335f24fb98ac902bbdd23f70dacab490
links:
- type: parent-child
  target: sofa-2o5jswaavfo35xoa
- type: validates
  target: sofa-f5ff02cc8fef9a1585ed9f6dc6b979dc
- type: validates
  target: sofa-04a4adac3ea6b2354eedad19cff2c7c6
- type: validates
  target: sofa-6261ba0a9c6095aff7258dfbc00c7112
- type: blocks
  target: sofa-33f32a78c65504f1a4224945d095235d
- type: blocks
  target: sofa-3ptutj52utoq23tp
attachments: []
---

`src/sofa/planning.py:19-20` add `self-improvement` to `PLANNING_PROCESSES`. `CONTRACTS` (`src/sofa/planning.py:29-70`) add `scan-retrospectives` and `compare-actual-to-estimate` (shared finding shape: `findings` array with kind, step, key, title, body, evidence, count). `checked_output` (`src/sofa/planning.py:309-410`) add a branch validating and bounding the finding list. `project` (`src/sofa/planning.py:544-680`) add a branch that persists each finding with `derived('sofa-self-improvement','finding',[kind,key])` + `ensure(...)` into queue `internal-enhancements`, writing metadata `producer`, `finding_kind`, `step`, `finding_key`, `first_run`, `last_run`, `watermark`, `seen_count`; repeat bumps `seen_count` once. Idempotent: replay of the same run trace creates nothing new.
