---
schema: 1
id: sofa-udn72c2f7jgqrtn6
title: sofa list command
type: chore
created: '2026-12-18T01:02:27Z'
author: sofa
source: null
external_ref: null
links:
- type: duplicates
  target: sofa-wbnrefr2htopa3iu
attachments: []
---

"sofa list" currently prints a complete list of taskIDs.
It should display a table of <taskid> <title> <priority> <type> <next step name> <# of dependent tasks>
THe list is ordered by execution priority, highest priority first, based on how the controller would pick tasks for execution.
