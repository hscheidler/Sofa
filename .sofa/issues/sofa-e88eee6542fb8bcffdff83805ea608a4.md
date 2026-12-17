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
- type: blocks
  target: sofa-294c5310b0bd3341bac4121534b61abc
attachments: []
---

Add public service_health(base, *, headers=None, timeout=10) in src/sofa/project_config.py next to model_inventory. endpoint = base.rstrip('/') after _local_v1_models_url validation; call local_json(url, headers or {}, None, timeout). On success return {'ok': True, 'endpoint': base.rstrip('/')} regardless of body shape. Catch ValueError (guard), diwan.Refused (gateway.py:91,95), HTTPError (gateway.py:96-101), OSError/URLError and return {'ok': False, 'endpoint': base.rstrip('/'), 'error': str(exc), 'remedy': <actionable hint>}; never raise. Import Refused/HTTPError/URLError alongside existing gateway import (:13). No consumer wiring.
