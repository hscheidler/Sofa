---
schema: 1
id: sofa-e48fb9ad0b0543e3319b92dda7e6ffa8
title: Pin rejected_head recoverability and full-suite green
type: task
created: '2026-12-14T23:07:23Z'
author: sofa
source: null
external_ref: sofa:task:sofa-e48fb9ad0b0543e3319b92dda7e6ffa8
links:
- type: parent-child
  target: sofa-zbnzckz7lkqg6d4r
- type: blocks
  target: sofa-6f542f2d0113e4974ec34de5585da7b0
- type: blocks
  target: sofa-740de81e3093077bcc2f42c1dcea4303
- type: blocks
  target: sofa-ybvmzxlcvzsxeumb
attachments: []
---

Checklist pass: read rework/publication path (src/sofa/promote.py:449-499, 538-560, src/sofa/implement.py:608-621, 1266) proves nothing clears impl.merge_conflict.rejected_head before successful publish (C6). Run existing promote tests unchanged, stubs at tests/sofa/test_promote.py:438,469,523,548,572 (C7). Run full unfiltered lint+types+suite, no new diagnostic versus baseline 791 passed (C8, C9). No production code edits; only fix any test regression caused by T1/T2.
