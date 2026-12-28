---
schema: 1
id: sofa-xdfhxyflstwn54sk
title: Extract named phases from Promoter.review
type: chore
created: '2026-12-25T06:42:00Z'
author: sofa
source: null
external_ref: sofa:quality-review:b035bf5fa0fd04b3d3adfc08e611539a
links:
- type: duplicates
  target: sofa-7bvibje77jv6thcl
attachments: []
---

Work class: refactoring
Quality review: daily · review-readability · component delivery · file level
Location: src/sofa/promote.py:Promoter.review
Observed: Review outcome and side-effect ordering are obscured by a long method with nested loops and compatibility branches.
Expected: A short review pipeline composed of named phase helpers and explicit result objects, with per-perspective/finding loops isolated.
Evidence: Observation enumerates these sequential phases inside one method and records nesting around `for name in names -> try/except -> if isinstance -> if saved.get` with repeated `_accepts(..., 'head')` branches. The method writes `adversarial_review`, logs, posts PR comments and branches to multiple next steps.
Suggested change: Extract helpers for resume/staleness, prompt context, carry/finding processing, decision and escalation, observation/PR side effects, and persistence; make review call them in an explicit order and return a small decision result.
Impact: high · Effort: l · Confidence: medium
Check/sensor: Run the review-focused tests such as `python -m unittest tests.sofa.test_delivery`; add or extend a Promoter.review ordering test and inspect that review is a short orchestration method.
Affected paths: src/sofa/promote.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

Promoter.review is roughly 200 lines and reaches about six nesting levels while performing resume, guard/criterion staleness, finding normalization, prompt context assembly, carry loops, decision routing, observation filing, PR commenting and branching to accept/polish/rework/gate.
Finding key: promoter-review-phases
