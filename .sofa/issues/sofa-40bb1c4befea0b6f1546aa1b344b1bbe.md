---
schema: 1
id: sofa-40bb1c4befea0b6f1546aa1b344b1bbe
title: 'Acceptance: C10-reproduction-sensor'
type: chore
created: '2026-12-14T11:19:09Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-40bb1c4befea0b6f1546aa1b344b1bbe
links: []
attachments: []
---

{"artifact":"tests/sofa/test_prove_guards_stale_drop.py","check":"PYTHONPATH=src python -m unittest tests.sofa.test_prove_guards_stale_drop -v","expected":"red now (AttributeError: Worker has no 'mutation_occurs'); cannot go green at aecacf4, requires PR #111's absent precheck+rejected routing; must not be edited to pass, superseded by C4/C5","id":"C10-reproduction-sensor","kind":"executable"}
