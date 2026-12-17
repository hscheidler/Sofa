---
schema: 1
id: sofa-7bc46ddbda8fe90c87c545ba41af2f33
title: Add pure scan module for retrospective findings
type: task
created: '2026-12-16T20:30:38Z'
author: sofa
source: null
external_ref: sofa:task:sofa-7bc46ddbda8fe90c87c545ba41af2f33
links:
- type: parent-child
  target: sofa-2o5jswaavfo35xoa
- type: validates
  target: sofa-e38c1c592233b36bfcc43aec2cbe6122
- type: validates
  target: sofa-df3018925d81f925d5ec20bcacabc7d4
- type: validates
  target: sofa-d3d5bee87b6f947243af41d41ea564a2
- type: blocks
  target: sofa-hn6gmkzjyv3n2kzh
attachments: []
---

Create `src/sofa/self_improvement.py` with a pure `scan(retros, watermarks, limit)` plus helpers. Input: iterable of retrospective dicts (the `*.retro.jsonl` payload from `LocalTraces.publish`, `src/sofa/project_planner.py:291-312`). Output: `{findings, next_watermarks}`. Aggregate triaged fields `missing`, `wanted`, `friction`, `cost`, `cheaper` by `(step, field, sha256(normalized text)[:32])`; finding key = `sha256(['2a', kind, step, field, normalized])`. No network, no store write, no `exec` of retro text; titles/descriptions bounded (title <=120 chars, body <=1000). Enforce cap `limit`. No timestamps in the key.
