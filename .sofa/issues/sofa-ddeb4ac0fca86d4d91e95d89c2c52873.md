---
schema: 1
id: sofa-ddeb4ac0fca86d4d91e95d89c2c52873
title: 'Acceptance: C10-project-build'
type: chore
created: '2026-12-13T15:27:28Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-ddeb4ac0fca86d4d91e95d89c2c52873
links: []
attachments: []
---

{"artifact":"config/process/process.sofa.yaml:322-325 (projects checks; applies every risk level)","check":"`python -m ruff check .`; `python -m mypy src/sofa src/ottoman src/diwan`; `PYTHONPATH=src python -m unittest discover -s tests -t . -p 'test_*.py'`","expected":"all exit 0, full unfiltered suite passes, no new ruff/mypy diagnostic","id":"C10-project-build","kind":"executable"}
