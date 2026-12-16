---
schema: 1
id: sofa-f138e26815b095a0b1fcab97fbdab9d4
title: Define POOL_KEYS and pool_row; build _pool from it
type: task
created: '2026-12-15T15:06:28Z'
author: sofa
source: null
external_ref: sofa:task:sofa-f138e26815b095a0b1fcab97fbdab9d4
links:
- type: parent-child
  target: sofa-hacvhit4wxkt6wne
- type: validates
  target: sofa-e7e256ea429e76f20e46f5f2ef9d6dcf
- type: validates
  target: sofa-db4f7d5ea4571de361803a659e29897f
- type: validates
  target: sofa-1c42595a618b2c126a0eca0d831250a6
attachments: []
---

Add shared pool-row vocabulary in src/sofa/planning.py beside step_context (:250-289): POOL_KEYS = frozenset({'id','title','description','path','labels','status','closed_at'}) and pool_row(record) returning exactly those seven keys from a tracker row (path and labels from metadata.sofa.source, labels as list(r.get('labels') or [])). Replace the inline dict literal at src/sofa/planning.py:281-284 with pool_row(r). Keep filtering (other path, untrusted, duplicate_of, stale closed) in step_context unchanged. Add tests/sofa/test_pool_row.py asserting set(pool_row(rec)) == POOL_KEYS and that a renamed key changes the set. Do not edit tests/sofa/test_planning_pool.py. Must hold: pool literal gone, step_context output identical, test_planning_pool.py:59-61 still green, no third projection added.
