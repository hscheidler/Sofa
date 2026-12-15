---
schema: 1
id: sofa-e9bfbfe1cbeed70612f5dc4646d085ec
title: 'Acceptance: c6-record-shape'
type: chore
created: '2026-12-14T17:19:53Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-e9bfbfe1cbeed70612f5dc4646d085ec
links: []
attachments: []
---

{"artifact":"src/sofa/checks.py:86-88","check":"diff src/sofa/checks.py:87-88 and grep consumers of report['checks']/diagnostics","expected":"non-timeout records keep existing keys (name, command, exit, diagnostics, counts, failures, passed); only timeout records gain 'output'; src/sofa/implement.py:682,714 callers unaffected","id":"c6-record-shape","kind":"checklist"}
