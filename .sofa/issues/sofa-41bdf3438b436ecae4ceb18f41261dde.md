---
schema: 1
id: sofa-41bdf3438b436ecae4ceb18f41261dde
title: Table renderer with six columns
type: task
created: '2026-12-19T23:46:43Z'
author: sofa
source: null
external_ref: sofa:task:sofa-41bdf3438b436ecae4ceb18f41261dde
links:
- type: parent-child
  target: sofa-udn72c2f7jgqrtn6
- type: blocks
  target: sofa-987e184d6033f33a29d651687553fde4
- type: blocks
  target: sofa-5rwine3k7gwhzpik
attachments: []
---

src/sofa/tasklist.py: add `render_table(rows)` returning fixed-width lines via a local `_table(headers, rows, *, right=())` mirroring src/sofa/report.py `_table` (do not import the private report helper). Header exactly `taskid  title  priority  type  next step  dependents`; dashes line; title cells through existing `_flatten`; right-align priority and dependents; cell source order id, title, priority (via `_priority`), type, step, dependents. Empty rows -> header + dashes only, trailing newline. Keep `render` and `build` untouched. New tests in tests/sofa/test_list_table_render.py: control chars in titles produce one line; zero claimable tasks yields header+dashes.
