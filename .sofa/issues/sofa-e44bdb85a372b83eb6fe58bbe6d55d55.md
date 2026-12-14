---
schema: 1
id: sofa-e44bdb85a372b83eb6fe58bbe6d55d55
title: Attach base-revision bodies to review packets
type: task
created: '2026-12-13T05:40:29Z'
author: sofa
source: null
external_ref: sofa:task:sofa-e44bdb85a372b83eb6fe58bbe6d55d55
links:
- type: parent-child
  target: sofa-k4nhlqzykaayiquv
- type: validates
  target: sofa-458cede2b2eaed2ad6ae7d14a2f1428d
attachments: []
---

In delivery.py review context build (src/sofa/delivery.py:474-475, 508-509), add base-revision bodies for every path the diff names under src/: resolve via files_at(tree, base) (delivery.py:77-84) plus git cat-file blob, same 200_000-char bound and skip rules as sources(). Keep existing sources shape; head bodies keep current content. Add tests/sofa/test_delivery_sources.py asserting a diff touching src/sofa/x.py yields head source and base-revision text in the packet without opening the tree.

## Rework instruction (operator, 2026-12-13)

The guard C5 must be a **discriminating sensor**: when the runner applies the guard's own declared mutation
(drop `-r` from `ls-tree` in `files_at`, src/sofa/delivery.py — so only flat paths resolve), the guard's *own*
case must fail — not some other test. Exercise a nested path: assert that the base-revision body of a
diff-touched `src/sofa/<file>.py` is retrievable through `files_at`, so the case fails under the mutation and
the proof records "pass" instead of "weak". Keep the rest of the change; only the guard case needs to
discriminate.
