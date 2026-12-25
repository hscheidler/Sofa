---
schema: 1
id: sofa-7bvibje77jv6thcl
title: Split the Promoter review pipeline out of the large worker class
type: chore
created: '2026-12-25T06:10:49Z'
author: sofa
source: null
external_ref: sofa:quality-review:789fcb22e9be951879a0bded1a9c0cb4
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-component-design · component delivery · component level
Location: src/sofa/promote.py:Promoter
Observed: Review protocol, forge transport, finding classification, staleness detection, and follow-up filing are tightly coupled in one class and one long method, so a local policy change crosses unrelated code and tests rely on broad end-to-end or source-text checks.
Expected: Extract a review coordinator and small collaborators for perspective selection/guard staleness, finding classification, forge comments/follow-up filing, and conflict resolution. Each collaborator should have a declared interface rather than runtime signature probing.
Evidence: The class spans roughly 2074 nonblank lines and ~40 methods; `Promoter.review` sequences resume, guard and criterion staleness, prompt assembly, carry loop, finding status updates, decision, scope selection, reroute, approval override, observation filing, adversarial-review write, logging, PR comments, and accept/polish/rework/gate escalation. `Promoter._accepts` uses `inspect.signature` to dispatch between historical and current callable arities, and `Promoter` also handles conflict resolution and follow-up filing.
Suggested change: Extract ReviewCoordinator plus GuardStaleness, FindingPolicy, ForgeReporter/FollowupFiler, and ConflictResolver collaborators; remove `_accepts` signature probing in favor of explicit protocols.
Impact: high · Effort: xl · Confidence: high
Check/sensor: Add focused unit tests for the extracted review components (for example `tests/sofa/test_promote_review_parts.py`), then run `python -m unittest tests.sofa.test_promote_review_parts tests.sofa.test_delivery_accept_receipts` plus the existing conformance suite to verify unchanged review behavior.
Affected paths: src/sofa/promote.py, src/sofa/implement.py, tests/sofa/delivery_conformance.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

`Promoter` bundles the entire review, guard-staleness, finding classification, forge/PR I/O, follow-up filing, and conflict-resolution workflow in one class. `Promoter.review` alone is roughly 200 lines with many sequential phases and nested branches. A policy change such as review-convergence rules, finding status handling, or comment posting requires editing this long method and several helpers inside the same class, and compatibility probing via `_accepts` hides which collaborator signatures are actually supported.
Finding key: promote-large-class
