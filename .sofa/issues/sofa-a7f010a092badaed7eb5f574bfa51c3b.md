---
schema: 1
id: sofa-a7f010a092badaed7eb5f574bfa51c3b
title: 'Acceptance: C1'
type: chore
created: '2026-12-14T19:31:46Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-a7f010a092badaed7eb5f574bfa51c3b
links: []
attachments: []
---

{"artifact":"src/sofa/model_pools.py","check":"`PYTHONPATH=src python -c 'import sofa.model_pools'`","expected":"ModuleNotFoundError today (red baseline observed); import succeeds after the change; module exposes load, validate, providers, local_ids, upstream, resolve, litellm_catalog.","id":"C1","kind":"executable"}
