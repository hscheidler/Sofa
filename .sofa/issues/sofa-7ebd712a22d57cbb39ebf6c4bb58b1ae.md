---
schema: 1
id: sofa-7ebd712a22d57cbb39ebf6c4bb58b1ae
title: 'Acceptance: c4-existing-refusal'
type: chore
created: '2026-12-13T10:21:53Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-7ebd712a22d57cbb39ebf6c4bb58b1ae
links: []
attachments: []
---

{"artifact":"src/sofa/project_config.py:480","check":"cd /source && grep -c 'operator binding exists but ledger is missing; restore it before running' src/sofa/project_config.py","expected":"1; exact prior text unchanged","id":"c4-existing-refusal","kind":"executable"}
