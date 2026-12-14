---
schema: 1
id: sofa-e88eee6542fb8bcffdff83805ea608a4
title: Add service_health probe helper
type: task
created: '2026-12-13T09:10:01Z'
author: sofa
source: null
external_ref: sofa:task:sofa-e88eee6542fb8bcffdff83805ea608a4
links:
- type: parent-child
  target: sofa-w3fgkhww3vocl32f
- type: validates
  target: sofa-d3a1f405a6639aee400786dd11de35a1
- type: validates
  target: sofa-1c4def5cc4688dbea3b4f750d8f0eec2
- type: validates
  target: sofa-97857bbb6bfff8883dfca6150bb45377
- type: validates
  target: sofa-325653028a48a2f6ff77f051600f7ea5
- type: validates
  target: sofa-b9ed881611b8516ffb99a73269c1bf81
- type: validates
  target: sofa-dcb596a9f204861eca1b16a4665bcd79
- type: validates
  target: sofa-d5416797de819ef48be291e08154ccbc
- type: validates
  target: sofa-c277cd8a14dc279c8cc8274835739459
- type: blocks
  target: sofa-294c5310b0bd3341bac4121534b61abc
attachments: []
---

Add public service_health(base, *, headers=None, timeout=10) in src/sofa/project_config.py next to model_inventory. endpoint = base.rstrip('/') after _local_v1_models_url validation; call local_json(url, headers or {}, None, timeout). On success return {'ok': True, 'endpoint': base.rstrip('/')} regardless of body shape. Catch ValueError (guard), diwan.Refused (gateway.py:91,95), HTTPError (gateway.py:96-101), OSError/URLError and return {'ok': False, 'endpoint': base.rstrip('/'), 'error': str(exc), 'remedy': <actionable hint>}; never raise. Import Refused/HTTPError/URLError alongside existing gateway import (:13). No consumer wiring.
