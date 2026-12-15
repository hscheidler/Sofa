---
schema: 1
id: sofa-fba0e350151ace15e82f8469ede0cb6b
title: 'Acceptance: c4'
type: chore
created: '2026-12-15T15:42:21Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-fba0e350151ace15e82f8469ede0cb6b
links: []
attachments: []
---

{"artifact":"tests/sofa/test_gateway_price_headroom.py","check":"Feed a catalog whose strata max_price prompt is 0.02, below both rate 0.024/M and cited list price 0.024/M; run the headroom assertion.","expected":"Guard fails; message states numeric headroom broken: rate 0.024/M (or list 0.024/M) is not below cap 0.02/M.","id":"c4","kind":"executable"}
