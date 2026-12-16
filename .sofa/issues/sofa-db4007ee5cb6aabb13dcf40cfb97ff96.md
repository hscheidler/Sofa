---
schema: 1
id: sofa-db4007ee5cb6aabb13dcf40cfb97ff96
title: 'Acceptance: C3'
type: chore
created: '2026-12-15T03:20:11Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-db4007ee5cb6aabb13dcf40cfb97ff96
links: []
attachments: []
---

{"artifact":"same module","check":"PYTHONPATH=src python -m unittest tests.sofa.test_report_ledger_shape","expected":"runs table without state column (and requests table without route/cost): _ledger returns empty for that half, no raise. Live probe today: 'no such column: state'. Operator answer sofa-uyzgtkfekxkgiczg covers any missing expected table/column.","id":"C3","kind":"executable"}
