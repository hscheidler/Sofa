---
schema: 1
id: sofa-fc25f41ad6009b44b8fefbc727481dfc
title: 'Acceptance: c3-valid-and-none-pass'
type: chore
created: '2026-12-15T12:06:00Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-fc25f41ad6009b44b8fefbc727481dfc
links: []
attachments: []
---

{"artifact":"tests/sofa/test_storage_closed_at_write_boundary.py","check":"store.update(item, set={'closed_at': '2026-01-02T03:04:05+00:00'}) and set={'closed_at': None}; assert round trip equals input and no error","expected":"Valid aware stamp and None round-trip unchanged; no false refusal","id":"c3-valid-and-none-pass","kind":"executable"}
