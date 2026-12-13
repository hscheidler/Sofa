---
schema: 1
id: sofa-7b9fee68f305cf3a6cc86598a8aebd56
title: 'Acceptance: C7'
type: chore
created: '2026-12-12T13:27:58Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-7b9fee68f305cf3a6cc86598a8aebd56
links: []
attachments: []
---

{"artifact":"src/sofa/controller.py:836-839; tests/sofa/test_controller_alarm.py","check":"new tests/sofa/test_controller_alarm.py::test_provider_budget_zero_raises_once","expected":"provider_budget()==0 across two advances -> exactly one alarm kind 'budget-zero'; budget restored then zero again -> a second episode alarm","id":"C7","kind":"executable"}
