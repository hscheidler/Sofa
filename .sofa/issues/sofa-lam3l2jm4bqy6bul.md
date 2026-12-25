---
schema: 1
id: sofa-lam3l2jm4bqy6bul
title: Centralize correction invalidation and avoid partially mutating the task before
  persist
type: chore
created: '2026-12-25T06:15:52Z'
author: sofa
source: null
external_ref: sofa:quality-review:ed289b71baff0bfdc9c3e410906a6319
links:
- type: duplicates
  target: sofa-qneep5zfp7prsicu
attachments: []
---

Work class: refactoring
Quality review: daily · review-state-resources · component delivery · component level
Location: src/sofa/delivery.py:Delivery.correct
Observed: Correction invalidates fields through duplicated key lists and mutates the supplied task dict before durable persistence succeeds.
Expected: One named constant or transition helper defines the invalidated fields; the next delivery state is built independently, persisted, and only then exposed, so a correction cannot leave stale evidence or a partially updated in-memory record.
Evidence: Recorded observation: correct performs d['history'].append, d.update, and d.pop over a six-key list ('verification','prediction','review','precheck','merge_check','approval_gate'), while a parallel six-key list is duplicated in the retained snapshot.
Suggested change: Define one INVALIDATED_AFTER_CORRECTION tuple and use it for both the history snapshot and removal. Build a corrected copy of the delivery metadata, call persist, and replace the caller-visible state only after persistence succeeds.
Impact: medium · Effort: s · Confidence: medium
Check/sensor: python -m unittest tests.sofa.test_delivery.CorrectionBranches; add a test asserting all six invalidated keys are absent after correct(), the history snapshot is complete, and an exception from persist leaves the original task unchanged.
Affected paths: src/sofa/delivery.py, tests/sofa/test_delivery.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

Delivery.correct mutates the caller's nested task metadata in place and enumerates the fields to invalidate twice: once in the retained history snapshot and again in the removal loop. The two lists can drift, leaving stale verification/review/precheck/merge evidence after a correction, and a persistence failure leaves the caller holding a partially corrected in-memory task.
Finding key: delivery-correct-duplicate-invalidation
