---
schema: 1
id: sofa-07df0dcad0e28b8493d5f98ad6ba5c8d
title: 'Acceptance: C9-build-clean'
type: chore
created: '2026-12-15T10:36:47Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-07df0dcad0e28b8493d5f98ad6ba5c8d
links: []
attachments: []
---

{"artifact":"config/process/process.sofa.yaml:339-341","check":"python -m ruff check . && python -m mypy src/sofa src/ottoman src/diwan && PYTHONPATH=src python -m unittest discover -s tests -t . -p 'test_*.py'","expected":"exit 0; full unfiltered suite pass; zero new ruff/mypy diagnostic on candidate revision","id":"C9-build-clean","kind":"executable"}
