---
schema: 1
id: sofa-5ba499ef67fbf937d7d13ddbf93dc17b
title: 'Acceptance: c6-doc-recovery'
type: chore
created: '2026-12-13T10:21:53Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-5ba499ef67fbf937d7d13ddbf93dc17b
links: []
attachments: []
---

{"artifact":"docs/design/requirements.md:468","check":"cd /source && grep -n 'sofa init' docs/design/requirements.md | grep -n 'ledger' ; grep -n 'delete' docs/design/requirements.md","expected":"exit 0; operator-recovery section names interrupted sofa init, delete .sofa/ledger.db, rerun","id":"c6-doc-recovery","kind":"executable"}
