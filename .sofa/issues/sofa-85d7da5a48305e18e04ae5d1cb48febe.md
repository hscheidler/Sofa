---
schema: 1
id: sofa-85d7da5a48305e18e04ae5d1cb48febe
title: Manual and event trigger path
type: task
created: '2026-12-13T05:39:39Z'
author: sofa
source: null
external_ref: sofa:task:sofa-85d7da5a48305e18e04ae5d1cb48febe
links:
- type: parent-child
  target: sofa-ngg7pgy3c4wipkvn
- type: validates
  target: sofa-f384a3a6718bb2c1e4b45a46e2291006
- type: blocks
  target: sofa-2c55ec4f517d38a194012b928cee76a3
- type: blocks
  target: sofa-kwnmvmhfcwlifbgn
- type: blocks
  target: sofa-lqzrpcphf5tgeynj
attachments: []
---

Route operator manual invocation and push events through serve_clients (controller.py:952-995): request dict appended under c.lock, drained in advance, same evaluation and idempotent fire path; reply accepted, not fired. Test test_manual_and_event_requests_use_same_trigger_path asserts one item per caller key and replay accepted without second item.
