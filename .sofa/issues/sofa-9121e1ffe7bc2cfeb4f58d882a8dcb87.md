---
schema: 1
id: sofa-9121e1ffe7bc2cfeb4f58d882a8dcb87
title: 'Acceptance: c1-writer-unit-unchanged'
type: chore
created: '2026-12-16T11:36:28Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-9121e1ffe7bc2cfeb4f58d882a8dcb87
links: []
attachments: []
---

{"artifact":"git diff 0777bf7 -- src/sofa/gateway.py","check":"git diff -U0 0777bf7 -- src/sofa/gateway.py | grep -E '^[+-].*begin_request\\(run, route'","expected":"empty output: writer still passes raw bound (bytes), no token conversion added","id":"c1-writer-unit-unchanged","kind":"executable"}
