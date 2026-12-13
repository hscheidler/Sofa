---
schema: 1
id: sofa-92e3743ff46bddf8ecc498f7b8d19af2
title: 'Acceptance: C-ledger-readonly'
type: chore
created: '2026-12-12T09:54:09Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-92e3743ff46bddf8ecc498f7b8d19af2
links: []
attachments: []
---

{"artifact":"src/sofa/report.py:101","check":"PYTHONPATH=src python -m unittest tests.sofa.test_dashboard.ReadOnlyTests","expected":"ledger bytes and mtime unchanged after dashboard build; only ?mode=ro open; absent today","id":"C-ledger-readonly","kind":"executable"}
