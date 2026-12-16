---
schema: 1
id: sofa-cae45e4cac9b5db40ac6406b755d58f1
title: 'Acceptance: c1'
type: chore
created: '2026-12-15T15:42:21Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-cae45e4cac9b5db40ac6406b755d58f1
links: []
attachments: []
---

{"artifact":"tests/sofa/test_gateway_price_headroom.py","check":"In CatalogBoundaryGuardTest.test_untouched_blocks_stay_pinned, feed a catalog whose strata input_cost_per_token is 3.0e-8 (fresh temp strata.yaml or patched loader) and run the guard.","expected":"Guard fails; message names strata input_cost_per_token, expected 2.4e-8, got 3.0e-8.","id":"c1","kind":"executable"}
