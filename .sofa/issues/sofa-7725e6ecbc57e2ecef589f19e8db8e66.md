---
schema: 1
id: sofa-7725e6ecbc57e2ecef589f19e8db8e66
title: 'Acceptance: C4'
type: chore
created: '2026-12-14T20:45:17Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-7725e6ecbc57e2ecef589f19e8db8e66
links: []
attachments: []
---

{"artifact":"src/sofa/research.py","check":"`python -c 'ast'` count of `ast.Constant` equal to `\"invalid search_issues arguments\"` in src/sofa/research.py","expected":"drops from 3 to 0 (all clauses reference the single `_SEARCH_ARGS` constant); measured before change: 3","id":"C4","kind":"executable"}
