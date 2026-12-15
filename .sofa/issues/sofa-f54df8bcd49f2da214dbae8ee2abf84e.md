---
schema: 1
id: sofa-f54df8bcd49f2da214dbae8ee2abf84e
title: 'Acceptance: c1'
type: chore
created: '2026-12-14T15:53:04Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-f54df8bcd49f2da214dbae8ee2abf84e
links: []
attachments: []
---

{"artifact":"src/sofa/research.py:41-52","check":"PYTHONPATH=src python -c 'from sofa.research import SEARCH; d=SEARCH[\"function\"][\"description\"].lower(); assert \"open issues\" not in d or \"closed\" in d; assert \"closed\" in d'","expected":"exit 0; description names closed-within-window rows and carries no open-only claim. Now exit 1 (`src/sofa/research.py:43` says 'Search the other open issues in this tracker').","id":"c1","kind":"executable"}
