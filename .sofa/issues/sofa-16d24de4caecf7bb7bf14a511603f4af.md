---
schema: 1
id: sofa-16d24de4caecf7bb7bf14a511603f4af
title: 'Acceptance: C5'
type: chore
created: '2026-12-15T12:40:57Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-16d24de4caecf7bb7bf14a511603f4af
links: []
attachments: []
---

{"artifact":"config/process/process.sofa.yaml:426-428; docs/design/process-definition.md:521-523","check":"python -m ruff check . && python -m mypy src/sofa src/ottoman src/diwan && PYTHONPATH=src python -m unittest discover -s tests -t . -p 'test_*.py'","expected":"exit 0, full suite pass, no new diagnostic","id":"C5","kind":"executable"}
