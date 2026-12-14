---
schema: 1
id: sofa-dfeb0dc852c40232069e00fd33bbdddc
title: 'Acceptance: C3'
type: chore
created: '2026-12-14T18:57:55Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-dfeb0dc852c40232069e00fd33bbdddc
links: []
attachments: []
---

{"artifact":"tests/sofa/test_runner.py","check":"`git diff -U0 -- tests/sofa/test_runner.py | grep -c '^[-+]\\s*self\\.assert'`","expected":"0: every assertion line byte-identical before and after","id":"C3","kind":"executable"}
