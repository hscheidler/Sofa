---
schema: 1
id: sofa-7f552ddec6bda296b4b228b90c86feba
title: 'Acceptance: c1'
type: chore
created: '2026-12-15T01:05:52Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-7f552ddec6bda296b4b228b90c86feba
links: []
attachments: []
---

{"artifact":"tests/diwan/test_ledger_refusal_diagnostics.py","check":"Reserve a run with tokens=2500, begin_request(run, route, max_input=4000, max_output=200) on a priced route; assert Refused message and ledger event detail.","expected":"Refused message names unit and both sides: booked input=4000 tokens, request output=200, step tokens used=0, step tokens reserve=2500, ceiling/worst numbers; event kind 'request-refused' carries run, step, max_input, max_output, tokens_used, tokens_reserve, worst, ceiling.","id":"c1","kind":"executable"}
