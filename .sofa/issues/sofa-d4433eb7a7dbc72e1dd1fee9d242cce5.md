---
schema: 1
id: sofa-d4433eb7a7dbc72e1dd1fee9d242cce5
title: Report dangling memory links
type: task
created: '2026-12-13T09:16:32Z'
author: sofa
source: null
external_ref: sofa:task:sofa-d4433eb7a7dbc72e1dd1fee9d242cce5
links:
- type: parent-child
  target: sofa-dlr2g4hy4gusqyqs
- type: validates
  target: sofa-b8130f4989cf65b14b16ac1734dd73f5
- type: blocks
  target: sofa-b320555f9a5d4c27ed80ea31cb273519
- type: blocks
  target: sofa-q7r5w56j3f5titbg
attachments: []
---

Scan `memory/*.md` front matter after issue checks. For each `links` target absent from `memory/`, append problem naming `memory/<key>.md` and missing target. Reuse memory parsing at src/ottoman/store.py:342-375. Change no memory note format and add no front-matter keys. Add C5 test.
