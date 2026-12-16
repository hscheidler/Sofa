---
schema: 1
id: sofa-08c4b0efbee346c1efdb1eacb13c384a
title: Count human gates per classifier step in the report
type: task
created: '2026-12-14T23:26:50Z'
author: sofa
source: null
external_ref: sofa:task:sofa-08c4b0efbee346c1efdb1eacb13c384a
links:
- type: discovered-from
  target: sofa-rxvstx26aiyerqeg
- type: validates
  target: sofa-7c8b6e6370f430134571642349342d31
- type: validates
  target: sofa-8122cb6523a18f48e8d2686f65544b35
attachments: []
---

Gate record does not name the step that opened it, and the report counts only total `sofa:waiting` (report.py:285). Add `step` to the decision record written by open_decision (decisions.py:17) and by planning project (planning.py:597-599,698), then report gates opened per step for the period. Three separate-defects escalations then appear as one number instead of requiring a transcript audit.
