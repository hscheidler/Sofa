---
schema: 1
id: sofa-630f321bcf4be24ebc96f533fbcd3b5f
title: Handle deletions without resurrection and prove idempotence
type: task
created: '2026-12-13T09:16:32Z'
author: sofa
source: null
external_ref: sofa:task:sofa-630f321bcf4be24ebc96f533fbcd3b5f
links:
- type: parent-child
  target: sofa-dlr2g4hy4gusqyqs
- type: validates
  target: sofa-a51e78ce04a6e52df332b6a78aa25c0d
- type: validates
  target: sofa-c46c14daacdc448042d75454faeccbd5
- type: blocks
  target: sofa-d4433eb7a7dbc72e1dd1fee9d242cce5
- type: blocks
  target: sofa-6wdbn6kmfxyjcmwm
attachments: []
---

For each issue id in history with missing master or state file: no `deleted` event -> problem, never import or recreate. `deleted` event -> report tombstoned, file stays absent. No tombstone record format introduced (docs/design/issue-tracker-design.md:91 keeps history). Run reconcile twice on clean fixture: second call `[]`, file bytes and hashes unchanged. Add C6 and C7 tests.
