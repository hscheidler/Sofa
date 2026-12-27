---
schema: 1
id: sofa-rsm32j7sgf747nt3
title: Bind review findings to explicit head and probe context
type: chore
created: '2026-12-25T06:52:29Z'
author: sofa
source: null
external_ref: sofa:quality-review:e396c6fca49a42d9601fcc04a2993ba0
links:
- type: duplicates
  target: sofa-bnmudiiy45kszg5x
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-input-handling · component delivery · function level
Location: src/sofa/promote.py:Promoter.file_followup/_review_head
Observed: Review evidence and follow-up filing can depend on ambient mutable worker state, making revision/probe binding order-dependent and potentially stale.
Expected: Every finding/follow-up operation receives an explicit immutable review context containing head and probes; no fallback to shared mutable worker attributes that can bind to a previous review.
Evidence: Smell observations record `file_followup` reading mutable worker attributes `self._review_head` and `self._review_probes` as fallbacks, together with `_accepts` signature probing and implicit call-order coupling.
Suggested change: Introduce a review context value (head and probes) passed explicitly through review, finding, and follow-up helpers, and remove mutable `_review_head`/`_review_probes` fallbacks.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: Add a unit test that sets a stale `_review_head`, invokes the finding/follow-up helper with an explicit current head, and asserts the explicit head is recorded or the call refuses. Run the relevant delivery/promote unit test module.
Affected paths: src/sofa/promote.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

Finding/follow-up paths can fall back to mutable per-worker `_review_head`/`_review_probes` attributes. Because these values are shared review state rather than explicit inputs, a finding can be attributed to a stale revision or stale probes if the review context changes or a helper call omits the optional arguments.
Finding key: promote-stale-review-head-context
