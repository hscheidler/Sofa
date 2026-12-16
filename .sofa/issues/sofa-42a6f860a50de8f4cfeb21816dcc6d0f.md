---
schema: 1
id: sofa-42a6f860a50de8f4cfeb21816dcc6d0f
title: 'Acceptance: c6'
type: chore
created: '2026-12-15T03:56:27Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-42a6f860a50de8f4cfeb21816dcc6d0f
links: []
attachments: []
---

{"artifact":"config/process/process.sofa.yaml:320-325","check":"python -m ruff check . ; python -m mypy src/sofa src/ottoman src/diwan ; PYTHONPATH=src python -m unittest discover -s tests -t . -p 'test_*.py'","expected":"all exit 0, full unfiltered suite green, no new ruff/mypy diagnostic","id":"c6","kind":"executable"}
