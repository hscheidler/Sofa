---
schema: 1
id: sofa-132dbbfc732faba89be4fa2b340e6a1b
title: 'Acceptance: C4'
type: chore
created: '2026-12-15T16:24:12Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-132dbbfc732faba89be4fa2b340e6a1b
links: []
attachments: []
---

{"artifact":"tests/sofa/test_gateway_price_headroom.py","check":"python -c 'from sofa.project_config import openrouter_rates; r=openrouter_rates(); print(r[\"deepseek/deepseek-v4.1-flash-1017\"])'","expected":"alias present, returns re-derived (input, output) floats equal to the new block values; executed surface, not text","id":"C4","kind":"executable"}
