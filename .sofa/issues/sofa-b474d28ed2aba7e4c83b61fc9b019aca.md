---
schema: 1
id: sofa-b474d28ed2aba7e4c83b61fc9b019aca
title: 'Acceptance: c1'
type: chore
created: '2026-12-14T11:39:43Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-b474d28ed2aba7e4c83b61fc9b019aca
links: []
attachments: []
---

{"artifact":"tests/ottoman/test_store.py","check":"tmpdir store; create a,b; overwrite both state files via _state_path(iid) with b'{'; call reconcile() without try/except","expected":"no raise; returns list of two strings; each starts 'unreadable state: ' and contains a.state.json / b.state.json name","id":"c1","kind":"executable"}
