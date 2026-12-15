---
schema: 1
id: sofa-18b7ed345e6e4e3fdfb724587cc0d0ba
title: 'Acceptance: C4-record-only-diff'
type: chore
created: '2026-12-15T23:06:03Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-18b7ed345e6e4e3fdfb724587cc0d0ba
links: []
attachments: []
---

{"artifact":"worktree diff at /source","check":"cd /source && git status --porcelain && git diff --name-only","expected":"changed paths only .sofa/issues/sofa-6cfe27d6d19c5207f7d3ecdb1d19ba92.md (optionally its .state.json); no path under src/ or tests/, so the change under review and the test file stay untouched","id":"C4-record-only-diff","kind":"executable"}
