---
schema: 1
id: sofa-c31f6cc0c994fc62d0c21e6bc59bde16
title: Pin sequential reviewer fan-out in promote
type: task
created: '2026-12-15T07:07:30Z'
author: sofa
source: null
external_ref: sofa:task:sofa-c31f6cc0c994fc62d0c21e6bc59bde16
links:
- type: parent-child
  target: sofa-uzqdvsdpiucixcnl
- type: validates
  target: sofa-dac02ecd6c94c1974f1cffcf0010383d
- type: blocks
  target: sofa-ihvu4mqoexcxku4y
attachments: []
---

Add guard test in test_promote.py recording model_turn overlap across 8 perspectives. Assert at most 1 verifier turn in flight inside one review step. No src change expected: promote.py:139-143 loops sequentially. Must hold: existing test_promote.py:81-93 PerspectiveTests unchanged and green. If guard fails, stop and report design assumption broken; do not refactor promote.py.
