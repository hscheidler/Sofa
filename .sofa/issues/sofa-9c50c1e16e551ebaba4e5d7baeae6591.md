---
schema: 1
id: sofa-9c50c1e16e551ebaba4e5d7baeae6591
title: 'Acceptance: timeout-pgid-recorded'
type: chore
created: '2026-12-14T11:10:33Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-9c50c1e16e551ebaba4e5d7baeae6591
links: []
attachments: []
---

{"artifact":"tests/sofa/test_checks.py","check":"tests/sofa/test_checks.py: run() with a forking compound command, timeout=1, real executor","expected":"report['checks'][0]['timeout']['pgid'] equals the spawned group id and timeout['group_killed'] is True; exit stays 124","id":"timeout-pgid-recorded","kind":"executable"}
