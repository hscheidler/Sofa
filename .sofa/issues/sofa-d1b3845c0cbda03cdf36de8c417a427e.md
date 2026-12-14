---
schema: 1
id: sofa-d1b3845c0cbda03cdf36de8c417a427e
title: 'Acceptance: C6-build'
type: chore
created: '2026-12-13T14:15:51Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-d1b3845c0cbda03cdf36de8c417a427e
links: []
attachments: []
---

{"artifact":"config/process/process.sofa.yaml:323-325","check":"Run project check commands from `config/process/process.sofa.yaml:323-325`: `python -m ruff check .`; `python -m mypy src/sofa src/ottoman src/diwan`; `PYTHONPATH=src python -m unittest discover -s tests -t . -p 'test_*.py'`.","expected":"Exit 0 for lint and types; full unfiltered unit suite passes on the candidate revision; no new ruff, mypy or test diagnostic.","id":"C6-build","kind":"executable"}
