---
schema: 1
id: sofa-4a3d75e72cc833b7a201ddbf8d5fa59c
title: 'Acceptance: C9'
type: chore
created: '2026-12-14T19:31:46Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-4a3d75e72cc833b7a201ddbf8d5fa59c
links: []
attachments: []
---

{"artifact":"config/process/process.sofa.yaml:330-334","check":"`python -m ruff check .` then `python -m mypy src/sofa src/ottoman src/diwan` then `PYTHONPATH=src python -m unittest discover -s tests -t . -p 'test_*.py'`","expected":"Exit zero on the candidate revision, full unfiltered suite, no new ruff/mypy diagnostic. Applies to every task (config/process/process.sofa.yaml:330-334). Environment caveat: sandbox-only errors (`getpwuid(): uid not found: 1000`, `sqlite3 disk I/O error`, missing `/workspaces`) are pre-existing here and must be shown pre-existing, not masked.","id":"C9","kind":"executable"}
