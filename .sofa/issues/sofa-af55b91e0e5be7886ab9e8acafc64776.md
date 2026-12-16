---
schema: 1
id: sofa-af55b91e0e5be7886ab9e8acafc64776
title: 'Acceptance: C8-build-and-full-suite'
type: chore
created: '2026-12-15T06:52:20Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-af55b91e0e5be7886ab9e8acafc64776
links: []
attachments: []
---

{"artifact":"config/process/process.sofa.yaml project_checks.sofa; tests/","check":"python -m ruff check . ; python -m mypy src/sofa src/ottoman src/diwan ; PYTHONPATH=src python -m unittest discover -s tests -t . -p 'test_*.py'","expected":"ruff and mypy exit 0 with no new diagnostic; unittest 875/875 pass (currently 873 passed, 2 errors). Hard rule at every risk level.","id":"C8-build-and-full-suite","kind":"executable"}
