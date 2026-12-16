---
schema: 1
id: sofa-e8ea9cf579f42f076bb1f55aac13c14c
title: 'Acceptance: C2'
type: chore
created: '2026-12-15T12:51:12Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-e8ea9cf579f42f076bb1f55aac13c14c
links: []
attachments: []
---

{"artifact":"src/sofa/storage.py:81-96","check":"real Store temp dir; store.update(item, set={'closed_at':'not-a-timestamp'}) inside try; source: operator decision sofa-5eavlp466ua52t2y","expected":"diwan.Refused raised, message names closed_at and the value; stored closed_at unchanged","id":"C2","kind":"executable"}
