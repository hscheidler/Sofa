---
schema: 1
id: sofa-ae9c591fff6c9ad512faa88b08ff0755
title: 'Acceptance: C0-gap-pin-no-revision'
type: chore
created: '2026-12-15T12:22:07Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-ae9c591fff6c9ad512faa88b08ff0755
links: []
attachments: []
---

{"artifact":"src/sofa/checks.py:152-196, src/sofa/runner.py:274-275, src/sofa/planning.py:308-315","check":"grep -n 'revision' src/sofa/checks.py src/sofa/runner.py src/sofa/planning.py | grep -c criterion","expected":"Gap pinned, not fixed: today no criterion schema or run_criteria record carries a revision, so a sha-pinned premise is executed in the candidate tree. Observed before change: no revision field in the criterion schema (src/sofa/runner.py:274-275) and record keys fixed to {id,command,exit,output,truncated,status,reason} (src/sofa/checks.py:162-163).","id":"C0-gap-pin-no-revision","kind":"executable"}
