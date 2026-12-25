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
- type: grouped-into
  target: sofa-aee3723ea94843cc474d6ffe8a715c61
attachments: []
---

Gate record does not name the step that opened it, and the report counts only total `sofa:waiting` (report.py:285). Add `step` to the decision record written by open_decision (decisions.py:17) and by planning project (planning.py:597-599,698), then report gates opened per step for the period. Three separate-defects escalations then appear as one number instead of requiring a transcript audit.
