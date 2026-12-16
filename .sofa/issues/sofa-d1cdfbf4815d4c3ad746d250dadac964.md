---
schema: 1
id: sofa-d1cdfbf4815d4c3ad746d250dadac964
title: 'Acceptance: D2'
type: chore
created: '2026-12-15T22:43:29Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-d1cdfbf4815d4c3ad746d250dadac964
links: []
attachments: []
---

{"artifact":"tests/install/test_gateway_probe_degrade.py:38-65","check":"cd /source && TMPDIR=/tmp python -m unittest tests.install.test_gateway_probe_degrade.GatewayProbeOSErrorDegrades","expected":"pass. Both still return None and log 'install:'. Removal must not turn degrade into abort, exception, or non-None. Observed now: pass (green before change).","id":"D2","kind":"executable"}
