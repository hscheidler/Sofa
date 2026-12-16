---
schema: 1
id: sofa-b4eda3d2dbd77237bedace08b04c15fc
title: 'Acceptance: C7'
type: chore
created: '2026-12-15T08:34:36Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-b4eda3d2dbd77237bedace08b04c15fc
links: []
attachments: []
---

{"artifact":"config/process/process.sofa.yaml:337-343","check":"python -m ruff check . && python -m mypy src/sofa src/ottoman src/diwan && PYTHONPATH=src python -m unittest discover -s tests -t . -p 'test_*.py'","expected":"ruff exit-zero, mypy exit-zero, full unfiltered suite passed, no new diagnostic. Unrun this pass.","id":"C7","kind":"executable"}
