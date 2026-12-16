---
schema: 1
id: sofa-cc1864e7993fcaac6d97aac5075a8e8a
title: 'Acceptance: C3'
type: chore
created: '2026-12-16T13:51:48Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-cc1864e7993fcaac6d97aac5075a8e8a
links: []
attachments: []
---

{"artifact":"test:tests/diwan/test_ledger_max_output_units.py (new)","check":"Same case with settle(rid, receipt, route, 11, 256) (input 11 > booked 10, output within max); plus a second case settling at exactly (10, 256).","expected":"Input-over-booked still Refused 'unexpected identity or usage'; exact-at-max settles with no exception. Condition neither inverted nor over-tightened.","id":"C3","kind":"executable"}
