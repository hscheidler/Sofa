---
schema: 1
id: sofa-a2e46088eff475fc170eb2e46fed2c0e
title: 'Acceptance: C4'
type: chore
created: '2026-12-12T07:15:53Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-a2e46088eff475fc170eb2e46fed2c0e
links: []
attachments: []
---

{"artifact":"tests/sofa/test_dashboard.py; src/diwan/__init__.py:93-96","check":"python3 -m unittest tests.sofa.test_dashboard.DashboardTests.test_recent_runs_reads_ledger_read_only","expected":"recent_runs returns id,item,step,state,timestamp,error,error_class newest-first; ledger opened mode=ro; no table changed","id":"C4","kind":"executable"}
