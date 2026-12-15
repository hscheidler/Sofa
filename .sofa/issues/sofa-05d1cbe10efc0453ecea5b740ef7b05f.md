---
schema: 1
id: sofa-05d1cbe10efc0453ecea5b740ef7b05f
title: 'Acceptance: C8'
type: chore
created: '2026-12-14T11:51:53Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-05d1cbe10efc0453ecea5b740ef7b05f
links: []
attachments: []
---

{"artifact":"config/process/process.sofa.yaml:326-335","check":"python -m ruff check . ; python -m mypy src/sofa src/ottoman src/diwan ; PYTHONPATH=src python -m unittest discover -s tests -t . -p 'test_*.py'","expected":"All three exit 0; full unfiltered suite passes (756 tests incl. new case); no new ruff/mypy diagnostic. Ruff E4/E9/F, mypy on src/sofa src/ottoman src/diwan (config/process/process.sofa.yaml:331-335).","id":"C8","kind":"executable"}
