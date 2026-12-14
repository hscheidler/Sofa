---
schema: 1
id: sofa-1b3bf9b8ef089446025e34ccdcef1ac2
title: 'Acceptance: C1'
type: chore
created: '2026-12-13T18:40:18Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-1b3bf9b8ef089446025e34ccdcef1ac2
links: []
attachments: []
---

{"artifact":"tests/sofa/test_promote.py","binding":"pending plan-and-tasks; implement task touches Promoter.review/scope_by_base","check":"TMPDIR=<writable> PYTHONPATH=src python3 -m unittest tests.sofa.test_promote.ScopeByBaseTests","expected":"out_of_scope finding whose probe result is absent is moved to in_scope with attribution introduced, no store.create call for it, and a major finding yields decision rework","id":"C1","kind":"executable","source":"acceptance 1; src/sofa/promote.py:141-156,257-294,319-320"}
