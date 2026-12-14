---
schema: 1
id: sofa-eb91dea175cf897eddf7b23ce619ef1d
title: 'Acceptance: C7'
type: chore
created: '2026-12-13T09:10:01Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-eb91dea175cf897eddf7b23ce619ef1d
links: []
attachments: []
---

{"artifact":"tests/sofa/test_profile.py:53 ; tests/sofa/ (project config tests)","check":"PYTHONPATH=src python -m unittest tests.sofa.test_profile tests.sofa.test_project -v","expected":"pass before and after change; model_inventory still raises ValueError on bad base and returns model dict on 200 (mocked at test_profile.py:53)","id":"C7","kind":"executable"}
