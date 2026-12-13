---
schema: 1
id: sofa-dca1bab1dfc3ebc0e65de7d462ceff86
title: 'Acceptance: C9'
type: chore
created: '2026-12-12T07:15:53Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-dca1bab1dfc3ebc0e65de7d462ceff86
links: []
attachments: []
---

{"artifact":"tests/sofa/test_dashboard.py","check":"python3 -m unittest tests.sofa.test_dashboard.DashboardTests.test_dashboard_never_writes_store","expected":"store spy sees only list()/ready(); no create/update/close call; ledger and state dir mtimes unchanged after one snapshot","id":"C9","kind":"executable"}
