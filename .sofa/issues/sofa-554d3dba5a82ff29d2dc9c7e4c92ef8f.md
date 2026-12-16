---
schema: 1
id: sofa-554d3dba5a82ff29d2dc9c7e4c92ef8f
title: 'Acceptance: c2-helper-refuses-naive'
type: chore
created: '2026-12-16T10:44:23Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-554d3dba5a82ff29d2dc9c7e4c92ef8f
links: []
attachments: []
---

{"artifact":"tests/sofa/test_decisions.py","check":"Call the shared deadline-parse helper directly with a naive stamp and with an aware stamp.","expected":"Naive raises Refused with the stamp text; aware returns the parsed datetime unchanged.","id":"c2-helper-refuses-naive","kind":"executable"}
