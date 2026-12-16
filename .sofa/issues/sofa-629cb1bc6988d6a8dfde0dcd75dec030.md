---
schema: 1
id: sofa-629cb1bc6988d6a8dfde0dcd75dec030
title: 'Acceptance: C5-unpinned-record-shape-kept'
type: chore
created: '2026-12-15T12:22:07Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-629cb1bc6988d6a8dfde0dcd75dec030
links: []
attachments: []
---

{"artifact":"tests/sofa/test_criterion_revision_guard.py, tests/sofa/test_criterion_checks.py:27-28","check":"PYTHONPATH=src python -m unittest tests.sofa.test_criterion_revision_guard.RevisionTests.test_revision_omitted_keeps_bound_record_shape","expected":"A criterion without revision runs in the candidate tree and its record key set stays exactly {id,command,exit,output,truncated,status,reason}, so the protected acceptance file tests/sofa/test_criterion_checks.py passes unedited. Red now by absence of the module.","id":"C5-unpinned-record-shape-kept","kind":"executable"}
