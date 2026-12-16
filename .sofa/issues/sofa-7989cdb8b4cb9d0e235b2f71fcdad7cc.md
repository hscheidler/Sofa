---
schema: 1
id: sofa-7989cdb8b4cb9d0e235b2f71fcdad7cc
title: 'Acceptance: c5-build-no-new-diagnostic'
type: chore
created: '2026-12-15T17:31:27Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-7989cdb8b4cb9d0e235b2f71fcdad7cc
links: []
attachments: []
---

{"artifact":"pyproject.toml:8-33; config/process/process.sofa.yaml:339-341","check":"python -m ruff check . && python -m mypy src/sofa src/ottoman src/diwan && PYTHONPATH=src python -m unittest discover -s tests -t . -p 'test_*.py'","expected":"exit 0 on all three, no new ruff (E4,E9,F) or mypy diagnostic, full unfiltered suite passes","id":"c5-build-no-new-diagnostic","kind":"executable"}
