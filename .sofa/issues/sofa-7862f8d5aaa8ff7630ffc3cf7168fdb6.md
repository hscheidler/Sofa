---
schema: 1
id: sofa-7862f8d5aaa8ff7630ffc3cf7168fdb6
title: 'Acceptance: C9'
type: chore
created: '2026-12-14T11:57:06Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-7862f8d5aaa8ff7630ffc3cf7168fdb6
links: []
attachments: []
---

{"artifact":"config/process/process.sofa.yaml:330-336","check":"`python -m ruff check .`; `python -m mypy src/sofa src/ottoman src/diwan`; `PYTHONPATH=src python -m unittest discover -s tests -t . -p 'test_*.py'`","expected":"All exit zero; full unfiltered suite passed; no new compiler/analyzer diagnostic on candidate revision","id":"C9","kind":"executable"}
