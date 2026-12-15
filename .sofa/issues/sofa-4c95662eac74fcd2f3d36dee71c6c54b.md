---
schema: 1
id: sofa-4c95662eac74fcd2f3d36dee71c6c54b
title: Record the check_sandbox failure contract in its docstring
type: task
created: '2026-12-15T06:52:20Z'
author: sofa
source: null
external_ref: sofa:task:sofa-4c95662eac74fcd2f3d36dee71c6c54b
links:
- type: parent-child
  target: sofa-hvok4yaplgap6dqy
- type: validates
  target: sofa-8dc2fb361883ffa3b7a4bbb451ab79c4
- type: validates
  target: sofa-94a8832c02f02129e728846e03bcd777
- type: validates
  target: sofa-af55b91e0e5be7886ab9e8acafc64776
- type: blocks
  target: sofa-00628b1e8324c86db974050ccfa3d3c3
attachments: []
---

Record the failure contract: extend check_sandbox docstring in src/sofa/research.py:210-218 stating every sandbox failure (nonzero returncode, timeout, spawn OSError) surfaces as diwan Refused naming the failed step. No TemporaryDirectory added (C7: at this revision check_sandbox creates none; adding one is unrequested scope). No signature change.
