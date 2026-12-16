---
schema: 1
id: sofa-ee731d1de5fcd8f50eed5e8fa891552c
title: 'Acceptance: C7'
type: chore
created: '2026-12-15T03:20:11Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-ee731d1de5fcd8f50eed5e8fa891552c
links: []
attachments: []
---

{"artifact":"new test via sofa.dashboard.build with real runs-only ledger","check":"PYTHONPATH=src python -m unittest (new test)","expected":"Renders zero figures; 'ledger unreadable' marker not printed for a missing-table shape. dashboard.py:92-106 currently turns the OperationalError into that marker; existing marker test (:392) mocks a raising reader so it still passes.","id":"C7","kind":"executable"}
