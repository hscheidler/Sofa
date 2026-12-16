---
schema: 1
id: sofa-5f8eed7a7c7dffd2012caa13f800679e
title: 'Acceptance: C5'
type: chore
created: '2026-12-15T15:06:28Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-5f8eed7a7c7dffd2012caa13f800679e
links: []
attachments: []
---

{"artifact":"tests/sofa/test_research_search_filters.py (new case)","check":"Build ctx = step_context(FakeStore(rows), item, dedupe pin, None); call tracker_for(ctx)(path=..., labels=..., closed=...); compare ids","expected":"Filters select planning-produced rows exactly as hand-built rows at :14-28. Red if pool key renamed. Absent now: no step_context call in that file (grep confirmed).","id":"C5","kind":"executable"}
