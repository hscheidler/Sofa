---
schema: 1
id: sofa-64ddc6ad88a92f2c21e2fa098bed194d
title: 'Acceptance: C1'
type: chore
created: '2026-12-13T14:20:21Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-64ddc6ad88a92f2c21e2fa098bed194d
links: []
attachments: []
---

{"artifact":"tests/sofa/test_gates.py","check":"PYTHONPATH=src python -m unittest tests.sofa.test_gates.GateResolveTests.test_operator_answered_question_resolves_inline","expected":"raise_gate returns None, no gate created, metadata.sofa.inline_answers has one entry source=operator","id":"C1","kind":"executable"}
