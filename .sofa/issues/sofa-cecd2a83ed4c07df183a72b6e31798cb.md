---
schema: 1
id: sofa-cecd2a83ed4c07df183a72b6e31798cb
title: 'Acceptance: C6'
type: chore
created: '2026-12-15T15:06:28Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-cecd2a83ed4c07df183a72b6e31798cb
links: []
attachments: []
---

{"artifact":"config/process/process.sofa.yaml project_checks.sofa","check":"ruff check . ; mypy src/sofa src/ottoman src/diwan ; PYTHONPATH=src python -m unittest discover -s tests -t . -p \"test_*.py\"","expected":"All green. Zero new compiler/analyzer diagnostics. Not run this step; only the two modules above ran.","id":"C6","kind":"executable"}
