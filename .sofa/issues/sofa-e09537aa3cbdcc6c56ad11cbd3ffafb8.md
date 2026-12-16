---
schema: 1
id: sofa-e09537aa3cbdcc6c56ad11cbd3ffafb8
title: 'Acceptance: C1'
type: chore
created: '2026-12-15T15:06:28Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-e09537aa3cbdcc6c56ad11cbd3ffafb8
links: []
attachments: []
---

{"artifact":"src/sofa/planning.py:275-289","check":"grep -rn '\"closed_at\": closed_at' src/sofa; new test assert set(pool_row(rec)) == POOL_KEYS","expected":"One definition site. Pool literal gone. Both modules read same names. Renaming key in POOL_KEYS breaks C2.","id":"C1","kind":"executable"}
