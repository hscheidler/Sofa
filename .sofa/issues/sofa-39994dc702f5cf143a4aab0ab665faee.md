---
schema: 1
id: sofa-39994dc702f5cf143a4aab0ab665faee
title: 'Acceptance: C3-build'
type: chore
created: '2026-12-14T23:24:50Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-39994dc702f5cf143a4aab0ab665faee
links: []
attachments: []
---

{"artifact":"config/process/process.sofa.yaml project_checks; pyproject.toml","check":"python -m ruff check . && python -m mypy src/sofa src/ottoman src/diwan && PYTHONPATH=src python -m unittest discover -s tests -t . -p 'test_*.py'","expected":"All three exit 0 on candidate revision; full 828-case suite (or larger) green; no new ruff/mypy/compiler diagnostic. No sanitizer target in this pure-Python project.","id":"C3-build","kind":"executable"}
