---
schema: 1
id: sofa-ff23f280f0fd9ad45b3c6adbad36cef2
title: Caveat define-done contract revision pin
type: task
created: '2026-12-15T17:31:27Z'
author: sofa
source: null
external_ref: sofa:task:sofa-ff23f280f0fd9ad45b3c6adbad36cef2
links:
- type: parent-child
  target: sofa-kborwh6yndy4pg5k
- type: validates
  target: sofa-299dd4b3f904adb6a3d96de6b0729567
- type: validates
  target: sofa-83ecf7c99c1f7def9d4970c89ea55916
attachments: []
---

Extend CONTRACTS['define-done'] src/sofa/planning.py:59-60 with one clause: optional revision (40-hex sha) is recorded with the criterion, not yet executed by run_criteria; the check still runs in candidate tree. Anchor on system: run_criteria src/sofa/checks.py:200-243 never reads revision, seven-key record :212-213 unchanged. After: contract text names pin and its enforcement gap; no code path changed. Wait for PR #242 merge first: at this checkout contract has no revision key (grep 0).
