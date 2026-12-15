---
schema: 1
id: sofa-cc7f5c4a9fa09c447466b816bcfdc39d
title: Gateway contract text
type: task
created: '2026-12-15T01:39:54Z'
author: sofa
source: null
external_ref: sofa:task:sofa-cc7f5c4a9fa09c447466b816bcfdc39d
links:
- type: parent-child
  target: sofa-4qlrvoyacfytirqh
- type: validates
  target: sofa-3d12b9ae39825c93316a8495ad4339bd
- type: blocks
  target: sofa-390a1de79aaf2434f891b2afa41197f0
- type: blocks
  target: sofa-uoibnsfptjpg4ryf
attachments: []
---

Remove stale bytes contract text in src/sofa/gateway.py:288-293 comment and :322 `_window_size` docstring; state max_input is a token estimate and the ledger prices and bounds tokens. Same file as P1, ordered after it.
