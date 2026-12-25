---
schema: 1
id: sofa-qneep5zfp7prsicu
title: Make Delivery.correct clear round evidence through one validated mutation
type: chore
created: '2026-12-25T06:19:39Z'
author: sofa
source: null
external_ref: sofa:quality-review:94bbae1052132ce705a993ae81f511a1
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-data-durability · component delivery · class level
Location: src/sofa/delivery.py:Delivery.correct
Observed: Round cleanup is encoded twice and mutates a caller-visible dict in place, so the durable state after rework depends on two lists staying synchronized and on when the caller persists it.
Expected: A single declared set of round-scoped fields drives both snapshotting and removal; the next-round dict is produced atomically, stale attestations are provably absent, and persistence is a single explicit step.
Evidence: The method performs d['history'].append, d.update and d.pop over a six-key list ('verification', 'prediction', 'review', 'precheck', 'merge_check', 'approval_gate'), while a parallel enumeration of the same key names builds the retained snapshot.
Suggested change: Replace the duplicated key lists and in-place updates with a round-state helper built from one constant set of fields; return/build the next delivery record and persist it once rather than mutating aliases across the task metadata.
Impact: high · Effort: m · Confidence: medium
Check/sensor: Extend tests.sofa.test_delivery.CorrectionBranches to populate all round-scoped keys, invoke Delivery.correct, and assert that the new round lacks every stale key while history records them; add a failing-persist case asserting no partially cleaned state is exposed.
Affected paths: src/sofa/delivery.py, tests/sofa/test_delivery.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

Delivery.correct mutates the caller-supplied nested delivery dict in place through several aliases and lists the round-scoped keys twice: once in a retained snapshot and again in a removal loop. If those lists drift, old verification, review, proof, or check records survive into the next correction round and can be read as current evidence by accept. In-place aliasing also exposes partially migrated state if persistence fails.
Finding key: correct-duplicate-key-cleanup
