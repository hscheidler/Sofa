---
schema: 1
id: sofa-f56cca0d724b352c97d72ff1bed1f7ce
title: 'Acceptance: C1'
type: chore
created: '2026-12-13T07:53:07Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-f56cca0d724b352c97d72ff1bed1f7ce
links: []
attachments: []
---

{"artifact":"pyproject.toml:8-32","check":"python -m ruff check . && python -m mypy src/sofa src/ottoman src/diwan","expected":"both exit 0; no new ruff or mypy diagnostic on candidate revision","id":"C1","kind":"executable"}
