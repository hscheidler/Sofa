---
schema: 1
id: sofa-2aa969b6a3d9fee8cf73994ad86eeb4a
title: 'Acceptance: C8'
type: chore
created: '2026-12-14T11:42:37Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-2aa969b6a3d9fee8cf73994ad86eeb4a
links: []
attachments: []
---

{"artifact":"src/sofa/decisions.py","check":"python -m ruff check . && python -m mypy src/sofa src/ottoman src/diwan && PYTHONPATH=src python -m unittest discover -s tests -t . -p 'test_*.py'","expected":"All exit 0, zero new ruff/mypy diagnostics, full suite green (756/756 once C1-C4,C7 are valid). Base: ruff 0, mypy 0, 755 pass / 1 error (broken sensor).","id":"C8","kind":"executable"}
