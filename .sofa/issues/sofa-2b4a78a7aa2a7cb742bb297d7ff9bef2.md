---
schema: 1
id: sofa-2b4a78a7aa2a7cb742bb297d7ff9bef2
title: 'Acceptance: C8'
type: chore
created: '2026-12-12T16:32:08Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-2b4a78a7aa2a7cb742bb297d7ff9bef2
links: []
attachments: []
---

{"artifact":"config/process/process.sofa.yaml:323-325","check":"project build commands: `python -m ruff check .`; `python -m mypy src/sofa src/ottoman src/diwan`; `PYTHONPATH=src python -m unittest discover -s tests -t . -p 'test_*.py'`","expected":"exit zero; full unfiltered suite passed; no new compiler, ruff, mypy or sanitizer diagnostic","id":"C8","kind":"executable"}
