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
- type: blocks
  target: sofa-00628b1e8324c86db974050ccfa3d3c3
- type: blocks
  target: sofa-7emmgprju3ostixz
- type: blocks
  target: sofa-m3a6oluj63t4oj3s
attachments: []
---

Record the failure contract: extend check_sandbox docstring in src/sofa/research.py:210-218 stating every sandbox failure (nonzero returncode, timeout, spawn OSError) surfaces as diwan Refused naming the failed step. No TemporaryDirectory added (C7: at this revision check_sandbox creates none; adding one is unrequested scope). No signature change.
