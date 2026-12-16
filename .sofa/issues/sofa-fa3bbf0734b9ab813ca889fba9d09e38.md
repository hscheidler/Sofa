---
schema: 1
id: sofa-fa3bbf0734b9ab813ca889fba9d09e38
title: 'Acceptance: c6-build-and-full-suite'
type: chore
created: '2026-12-15T09:36:03Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-fa3bbf0734b9ab813ca889fba9d09e38
links: []
attachments: []
---

{"artifact":"config/process/process.sofa.yaml:335-345","check":"python -m ruff check . && python -m mypy src/sofa src/ottoman src/diwan && env -u GIT_DIR -u GIT_WORK_TREE PYTHONPATH=src python -m unittest discover -s tests -t . -p 'test_*.py'","expected":"All three exit zero on candidate revision; no new ruff/mypy diagnostic, no new or filtered unit failure.","id":"c6-build-and-full-suite","kind":"executable"}
