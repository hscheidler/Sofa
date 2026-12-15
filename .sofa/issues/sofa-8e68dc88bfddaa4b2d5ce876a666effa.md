---
schema: 1
id: sofa-8e68dc88bfddaa4b2d5ce876a666effa
title: 'Acceptance: c1-token-estimate-seam'
type: chore
created: '2026-12-15T01:39:54Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-8e68dc88bfddaa4b2d5ce876a666effa
links: []
attachments: []
---

{"artifact":"src/sofa/gateway.py:290-293,322","check":"new test: token_estimate(b) returns int, monotonic, b//4 <= est(b) <= b; single seam used by window compare and begin_request","expected":"one helper, no second bytes/token constant in callers","id":"c1-token-estimate-seam","kind":"executable"}
