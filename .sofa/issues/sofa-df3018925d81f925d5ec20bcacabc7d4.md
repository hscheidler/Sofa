---
schema: 1
id: sofa-df3018925d81f925d5ec20bcacabc7d4
title: 'Acceptance: c2-scan-idempotent'
type: chore
created: '2026-12-16T20:30:38Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-df3018925d81f925d5ec20bcacabc7d4
links: []
attachments: []
---

{"artifact":"tests/sofa/test_self_improvement.py","check":"Red test: scan(same retros, watermarks from pass 1) must return zero findings and unchanged next_watermarks. Dedupe key = sha256 of ('2a', kind, step, field, normalized text); no timestamp.","expected":"Second scan over unchanged input returns findings==[] and identical watermarks; no new item id","id":"c2-scan-idempotent","kind":"executable"}
