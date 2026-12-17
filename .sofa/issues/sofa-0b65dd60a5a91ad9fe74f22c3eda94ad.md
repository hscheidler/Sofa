---
schema: 1
id: sofa-0b65dd60a5a91ad9fe74f22c3eda94ad
title: 'Acceptance: C5'
type: chore
created: '2026-12-15T12:22:32Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-0b65dd60a5a91ad9fe74f22c3eda94ad
links: []
attachments: []
---

{"artifact":"config/process/process.sofa.yaml:338-341","check":"python -m ruff check . ; python -m mypy src/sofa src/ottoman src/diwan ; PYTHONPATH=src python -m unittest discover -s tests -t . -p 'test_*.py'. All exit 0, full unfiltered suite, no new ruff/mypy diagnostic.","expected":"Every task at every risk level keeps this rule. End-state criterion: only checkable after implementation.","id":"C5","kind":"executable"}
