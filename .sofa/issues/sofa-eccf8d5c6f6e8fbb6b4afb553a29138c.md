---
schema: 1
id: sofa-eccf8d5c6f6e8fbb6b4afb553a29138c
title: 'Acceptance: C3-full-suite'
type: chore
created: '2026-12-14T11:19:09Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-eccf8d5c6f6e8fbb6b4afb553a29138c
links: []
attachments: []
---

{"artifact":"config/process/process.sofa.yaml:333","check":"PYTHONPATH=src python -m unittest discover -s tests -t . -p 'test_*.py'","expected":"exit 0, full unfiltered suite green, 0 failures/errors; the stray failing tests/sofa/test_prove_guards_stale_drop.py must not be in the candidate tree","id":"C3-full-suite","kind":"executable"}
