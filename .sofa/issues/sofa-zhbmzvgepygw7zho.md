---
schema: 1
id: sofa-zhbmzvgepygw7zho
title: Severity and finding-status vocabulary has three owners with independently
  derived rankings
type: chore
created: '2026-12-21T06:42:42Z'
author: sofa
source: null
external_ref: sofa:quality-review:b077e3febe3b588b44c052d6a519f6ff
links:
- type: duplicates
  target: sofa-xb2in3rchjnu6t42
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-contract · component delivery · component level
Location: src/sofa/delivery.py:review_result / sev_rank / worsened; src/sofa/promote.py:SEVERITY / severity_rank; src/sofa/model_values.py:SEVERITIES / FINDING_STATUSES
Observed: One concept (how bad is a finding, is it open) is ranked by model_values' canonical enum, promote's tuple index and delivery's rank map; adding or reordering a severity edits several sites and the orderings can diverge.
Expected: A single exported ordering with one rank function, consumed by both the delivery-side pooling and promote's stricter/route_review decision.
Evidence: promote.py defines `SEVERITY = ("trivial", "minor", "major", "critical", "unknown")` and `severity_rank` computes `SEVERITY.index(severity) if severity in SEVERITY else len(SEVERITY)` after `canonical_enum(severity, SEVERITIES)`; delivery keeps its own SEVERITY_RANK (`{name: rank for rank, name in enumerate(SEVERITY[:-1])}`) with sev_rank/worsened (tests/sofa/test_delivery.py imports `sev_rank, worsened` from sofa.delivery) and imports `finding_status` from promote to decide openness, while promote imports FINDING_STATUSES from model_values.
Suggested change: Define SEVERITY ordering and rank() once in model_values, delete promote's SEVERITY/severity_rank and delivery's SEVERITY_RANK, and have both import the shared ordering; keep finding_status in one module.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: New test asserting delivery's sev_rank/worsened and promote.severity_rank agree for every member of model_values.SEVERITIES (and for an unknown value), replacing local tuples; python -m unittest tests.sofa.test_delivery.
Affected paths: src/sofa/delivery.py, src/sofa/promote.py, src/sofa/model_values.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Delivery's review aggregation, promote's escalation routing and model_values' canonical enums each define or re-derive severity ordering, so the same finding can rank differently depending on which module asks. Expected: model_values exports the single ordered severity/status vocabulary; delivery and promote consume it and never re-implement index math or fallbacks.
Finding key: severity-vocabulary-split
