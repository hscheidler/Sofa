---
schema: 1
id: sofa-53e1bd72b27b2cce3c9fea187d62f1d6
title: 'Acceptance: d2-real-settle-overspend'
type: chore
created: '2026-12-16T16:16:11Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-53e1bd72b27b2cce3c9fea187d62f1d6
links: []
attachments: []
---

{"artifact":"tests/diwan","check":"real Ledger: begin_request with small max_input, then settle with input_tokens above it","expected":"settle raises Refused 'unexpected identity or usage'; requests row settled with input=tin; pool paused 'unexpected identity or usage; output quarantined'; run state failed 'quarantined receipt'","id":"d2-real-settle-overspend","kind":"executable"}
