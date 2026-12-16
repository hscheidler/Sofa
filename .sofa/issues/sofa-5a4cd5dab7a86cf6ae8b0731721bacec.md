---
schema: 1
id: sofa-5a4cd5dab7a86cf6ae8b0731721bacec
title: 'Acceptance: c0-reproduction-sensor'
type: chore
created: '2026-12-15T01:39:54Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-5a4cd5dab7a86cf6ae8b0731721bacec
links: []
attachments: []
---

{"artifact":"tests/diwan/test_ledger_max_input_units.py","check":"PYTHONPATH=src python -m unittest tests.diwan.test_ledger_max_input_units -v","expected":"2 tests pass: 4000-byte prompt accepted against 2500-token reserve; settle refuses real input overrun. setUp uses Ledger(path) from Ledger.create(path,soft,hard)","id":"c0-reproduction-sensor","kind":"executable"}
