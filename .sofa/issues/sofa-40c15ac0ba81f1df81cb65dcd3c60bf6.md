---
schema: 1
id: sofa-40c15ac0ba81f1df81cb65dcd3c60bf6
title: Pool and richer search rows for every research step
type: task
created: '2026-12-15T10:36:47Z'
author: sofa
source: null
external_ref: sofa:task:sofa-40c15ac0ba81f1df81cb65dcd3c60bf6
links:
- type: parent-child
  target: sofa-ec5m3i2d55yszfhv
- type: validates
  target: sofa-f64fee3c1f9056076358ca5a1d967537
- type: validates
  target: sofa-6108cf43d12d9158aaac4f0b1e1aac79
- type: validates
  target: sofa-5196aaed18e87c324e60e014e26dbdbb
- type: blocks
  target: sofa-jocicdqiifyknspw
attachments: []
---

Move pool build out of dedupe-only branch so every RESEARCH_STEPS name gets it. Init ctx['_shown'] = set() for non-dedupe or tracker_for raises KeyError src/sofa/runner.py:470. Pool rows add type (r['type']) and links (r.get('links') or []) beside existing path/labels/status/closed_at src/sofa/planning.py:266-270. search_issues rows project id,title,description[:800],path,labels,status,closed_at,type,links src/sofa/runner.py:478-481 (ranked shortlist branch must also carry them; extend shortlist return or map post-hoc). Envelope, 100 cap, _shown tracking unchanged. Invariant: dedupe compared still from _shown src/sofa/planning.py:378.
