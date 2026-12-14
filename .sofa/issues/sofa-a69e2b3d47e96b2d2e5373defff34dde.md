---
schema: 1
id: sofa-a69e2b3d47e96b2d2e5373defff34dde
title: 'Acceptance: C8-docstring-matches-contract'
type: chore
created: '2026-12-13T09:26:00Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-a69e2b3d47e96b2d2e5373defff34dde
links: []
attachments: []
---

{"artifact":"src/sofa/dashboard.py","check":"grep -n 'never opens a network connection' src/sofa/dashboard.py","expected":"no match; docstring states loopback-only serving per docs/design/dashboard-design.md:47-50","id":"C8-docstring-matches-contract","kind":"executable"}
