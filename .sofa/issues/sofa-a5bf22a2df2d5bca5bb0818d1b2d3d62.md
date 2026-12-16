---
schema: 1
id: sofa-a5bf22a2df2d5bca5bb0818d1b2d3d62
title: 'Acceptance: C5-healthy-gateway-still-succeeds'
type: chore
created: '2026-12-15T11:35:12Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-a5bf22a2df2d5bca5bb0818d1b2d3d62
links: []
attachments: []
---

{"artifact":"src/install/install.py:143-150","check":"PYTHONPATH=src python -m unittest tests.install.test_gateway_probe_degrade -v","expected":"Probe exit 0 returns target; existing venv not recreated","id":"C5-healthy-gateway-still-succeeds","kind":"executable"}
