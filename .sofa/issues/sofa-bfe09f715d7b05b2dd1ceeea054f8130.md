---
schema: 1
id: sofa-bfe09f715d7b05b2dd1ceeea054f8130
title: 'Acceptance: C1'
type: chore
created: '2026-12-15T11:21:57Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-bfe09f715d7b05b2dd1ceeea054f8130
links: []
attachments: []
---

{"artifact":"tests/sofa/test_tasklist_adopt_invalid.py","check":"PYTHONPATH=src python -m unittest tests.sofa.test_tasklist_adopt_invalid -k rev_null","expected":"reconcile() returns a problem naming iid and field rev; history has no event kind 'imported'; state labels contain 'sofa:needs-inspection'; <iid>.md and <iid>.state.json still exist","id":"C1","kind":"executable"}
