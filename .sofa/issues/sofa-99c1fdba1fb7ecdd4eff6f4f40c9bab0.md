---
schema: 1
id: sofa-99c1fdba1fb7ecdd4eff6f4f40c9bab0
title: 'Acceptance: C7'
type: chore
created: '2026-12-14T21:19:22Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-99c1fdba1fb7ecdd4eff6f4f40c9bab0
links: []
attachments: []
---

{"artifact":"config/process/process.sofa.yaml:327-334 (project_checks.sofa.commands)","check":"PYTHONPATH=src python -m unittest discover -s tests -t . -p 'test_*.py'; python -m ruff check .; python -m mypy src/sofa src/ottoman src/diwan","expected":"Full unfiltered suite passes; ruff and mypy exit zero; no new diagnostic on the candidate revision","id":"C7","kind":"executable"}
