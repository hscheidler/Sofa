---
schema: 1
id: sofa-e7e256ea429e76f20e46f5f2ef9d6dcf
title: 'Acceptance: C2'
type: chore
created: '2026-12-15T15:06:28Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-e7e256ea429e76f20e46f5f2ef9d6dcf
links: []
attachments: []
---

{"artifact":"tests/sofa/test_planning_pool.py:60-61","check":"PYTHONPATH=src python -m unittest tests.sofa.test_planning_pool","expected":"Every planning-produced pool row has exactly {id,title,description,path,labels,status,closed_at}. Green before and after. Already green: 7 tests OK.","id":"C2","kind":"executable"}
