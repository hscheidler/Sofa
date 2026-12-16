---
schema: 1
id: sofa-cec2d0b116f152bced0dfa9b0adaa391
title: 'Acceptance: c1-unresolved-ref-recorded'
type: chore
created: '2026-12-15T12:00:26Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-cec2d0b116f152bced0dfa9b0adaa391
links: []
attachments: []
---

{"artifact":">>> tests/sofa/test_implement.py\n<<<","check":"PYTHONPATH=src python -m unittest tests.sofa.test_implement.ReproduceProjectionTests.test_unresolved_reproduction_ref_is_recorded","expected":">>> test passes\n- test_ref points at absent module\n- record says not resolved, with ModuleNotFoundError text\n<<<","id":"c1-unresolved-ref-recorded","kind":"executable"}
