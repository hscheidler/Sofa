---
schema: 1
id: sofa-8f5fde0fe3eb11dd0b63b6e5e7aec592
title: 'Acceptance: c4'
type: chore
created: '2026-12-13T16:25:33Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-8f5fde0fe3eb11dd0b63b6e5e7aec592
links: []
attachments: []
---

{"artifact":"tests/sofa/test_delivery.py (new test_park); src/sofa/delivery.py:353-358; src/sofa/planning.py:545","check":"PYTHONPATH=src python -m unittest tests.sofa.test_delivery.CorrectionBranches.test_park","expected":"absent now, green after change; next_step 'parked', park_reason starts 'Correction limit 0: ', delivery.round 0, store.update add ['sofa:q-failed-work'] remove ['sofa:next-implement','sofa:q-ready']","id":"c4","kind":"executable"}
