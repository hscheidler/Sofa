---
schema: 1
id: sofa-7c2e182301ba7cfdcc0df31852a99afa
title: 'Acceptance: C2-cap-above-rate'
type: chore
created: '2026-12-14T02:17:06Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-7c2e182301ba7cfdcc0df31852a99afa
links: []
attachments: []
---

{"artifact":"tests/sofa/test_gateway_price_headroom.py","check":"PYTHONPATH=src python -m unittest tests.sofa.test_gateway_price_headroom.VerifierRoutePriceHeadroomTest.test_glm_route_cap_is_strictly_above_list_price -v","expected":"PASS after fix; before fix RED via price assertion (cap 0.04/0.08 == rate 4.0e-8/8.0e-8 x1e6, config/gateway/strata.yaml:48-54), never via route-not-found","id":"C2-cap-above-rate","kind":"executable"}
