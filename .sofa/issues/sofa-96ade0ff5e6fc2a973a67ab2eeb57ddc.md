---
schema: 1
id: sofa-96ade0ff5e6fc2a973a67ab2eeb57ddc
title: 'Acceptance: C6-build-and-full-suite'
type: chore
created: '2026-12-15T14:59:03Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-96ade0ff5e6fc2a973a67ab2eeb57ddc
links: []
attachments: []
---

{"artifact":"config/process/process.sofa.yaml:339-343","check":"python -m ruff check . ; python -m mypy src/sofa src/ottoman src/diwan ; PYTHONPATH=src python -m unittest discover -s tests -t . -p 'test_*.py'","expected":"All exit zero, full unfiltered suite, no new ruff/mypy diagnostic","id":"C6-build-and-full-suite","kind":"executable"}
