---
schema: 1
id: sofa-ecf69b0f2af1961a8de640b84dcb27ad
title: 'Acceptance: C10'
type: chore
created: '2026-12-13T14:20:21Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-ecf69b0f2af1961a8de640b84dcb27ad
links: []
attachments: []
---

{"artifact":"pyproject.toml + tests/","check":"ruff check . && mypy src/sofa src/ottoman src/diwan && PYTHONPATH=src python -m unittest discover -s tests -t . -p 'test_*.py'","expected":"exit 0, no new ruff/mypy diagnostic, full suite green","id":"C10","kind":"executable"}
