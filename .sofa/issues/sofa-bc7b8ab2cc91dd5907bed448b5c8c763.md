---
schema: 1
id: sofa-bc7b8ab2cc91dd5907bed448b5c8c763
title: 'Acceptance: c5'
type: chore
created: '2026-12-12T20:15:09Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-bc7b8ab2cc91dd5907bed448b5c8c763
links: []
attachments: []
---

{"artifact":"config/process/process.sofa.yaml:323-325","check":"python -m ruff check . && python -m mypy sofa && python -m unittest discover -s tests -p 'test_*.py'","expected":"all exit 0; no new ruff, mypy or test diagnostic","id":"c5","kind":"executable"}
