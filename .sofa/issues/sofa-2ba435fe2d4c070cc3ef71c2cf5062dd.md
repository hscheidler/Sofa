---
schema: 1
id: sofa-2ba435fe2d4c070cc3ef71c2cf5062dd
title: 'Acceptance: c4-build-clean'
type: chore
created: '2026-12-16T18:09:28Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-2ba435fe2d4c070cc3ef71c2cf5062dd
links: []
attachments: []
---

{"artifact":"config/process/process.sofa.yaml project_checks.sofa","check":"python -m ruff check . && python -m mypy src/sofa src/ottoman src/diwan","expected":"both exit 0, no new lint or type diagnostic","id":"c4-build-clean","kind":"executable"}
