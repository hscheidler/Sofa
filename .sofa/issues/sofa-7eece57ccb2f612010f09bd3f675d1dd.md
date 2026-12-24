---
schema: 1
id: sofa-7eece57ccb2f612010f09bd3f675d1dd
title: Update search_issues schema documentation
type: task
created: '2026-12-23T13:57:55Z'
author: sofa
source: null
external_ref: sofa:task:sofa-7eece57ccb2f612010f09bd3f675d1dd
links:
- type: parent-child
  target: sofa-szren4556iwekzdf
- type: blocks
  target: sofa-9097d143c631cad1871832c413363771
attachments: []
---

Update src/sofa/research.py:SEARCH function description and parameter properties to name text, offset, limit, description_limit, envelope offset/limit, defaults, and per-step repeat caching; remove stale open-only/100-only wording; ensure properties declare integer/string types. Verify checklist C10 and C9 regression suite.
