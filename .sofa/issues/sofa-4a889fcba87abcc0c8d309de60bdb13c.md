---
schema: 1
id: sofa-4a889fcba87abcc0c8d309de60bdb13c
title: 'Acceptance: c5-lint-types'
type: chore
created: '2026-12-13T17:04:19Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-4a889fcba87abcc0c8d309de60bdb13c
links: []
attachments: []
---

{"artifact":"config/process/process.sofa.yaml:330-338","check":"python -m ruff check . && python -m mypy src/sofa src/ottoman src/diwan","expected":"both exit 0; no new ruff or mypy diagnostic","id":"c5-lint-types","kind":"executable"}
