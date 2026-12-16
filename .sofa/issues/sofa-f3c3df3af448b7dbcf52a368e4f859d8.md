---
schema: 1
id: sofa-f3c3df3af448b7dbcf52a368e4f859d8
title: 'Acceptance: C9'
type: chore
created: '2026-12-15T16:32:02Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-f3c3df3af448b7dbcf52a368e4f859d8
links: []
attachments: []
---

{"artifact":"src/sofa/controller.py:777-793","check":"sweep retires worker-less reserved runs and frees the ledger slot so a later delivery claim no longer reads 'Chufu slot occupied' (delivery.py:266) and the item is offered/retried","expected":"item re-claimable after sweep, no operator action","id":"C9","kind":"checklist"}
