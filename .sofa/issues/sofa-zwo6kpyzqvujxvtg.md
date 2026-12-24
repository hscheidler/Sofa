---
schema: 1
id: sofa-zwo6kpyzqvujxvtg
title: Whether a finding blocks is decided by strings the reviewed model writes
type: chore
created: '2026-12-21T07:01:54Z'
author: sofa
source: null
external_ref: sofa:quality-review:9833a350cc95215c34a4ec73b0de1ca1
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-access-control · component delivery · component level
Location: src/sofa/promote.py:finding_status
Observed: Trust in the reviewed party's own text decides (a) whether a finding is open, (b) which prior finding a new report is collapsed into, and (c) how severe it is; no verified artifact is required to close a finding.
Expected: Finding status is derived from verifiable evidence (a criterion record, a proof/diff check) or an independent verifier's confirmation; a supplied signature is honoured only when it equals the recomputed one; severity is floored at the task's classified change_risk; every status transition records the evidence that closed it.
Evidence: FINDING_STATUS = ("open", "addressed", "follow-up") with the comment "A reviewer that fixed, closed or filed a finding says so in `owner`; read that when `status` is absent, so an older-style finding is still classified"; delivery.review_result computes the dedupe signature from "provided signature / cause / digest of attribution+location+scenario" and re-pools occurrences by open status and severity; route_review/decide select the decision from open severities and verdict words; DELIVERY_CONTRACTS['risk-audit'] already requires change_risk "never below the classified change_risk", a floor that is not applied to finding severity.
Suggested change: Recompute signatures server-side and ignore reviewer-supplied ones on mismatch; derive `addressed` only from a verifier-confirmed artifact (or a recorded human decision) rather than `owner` prose; clamp finding severity with the same floor used for change_risk and record the floor in the finding.
Impact: high · Effort: m · Confidence: medium
Check/sensor: Unit tests over review_result/finding_status: a finding whose `owner` says 'addressed' but whose location/scenario is new stays open; a supplied signature equal to an already-addressed finding's does not absorb the new report; a critical finding reported with severity 'trivial' ranks at the classified risk (python -m unittest tests.sofa.test_delivery -v).
Affected paths: src/sofa/promote.py, src/sofa/delivery.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The review outcome is derived from model-authored fields: finding status comes from a `status` string or, when absent, from prose/markers in `owner`; the dedupe signature may be a reviewer-supplied value; and severity is a model-chosen token. A turn that benefits from not blocking (the implementer's own rework reply, or a reviewer reporting under an existing signature) can move a new finding to addressed/follow-up, reuse a signature that an already-closed finding owns, or downgrade a critical finding's severity below the task's classified risk — and the merge path then treats the change as clean. The codebase already states the anti-downgrade rule for risk selection, but it is not applied to findings.
Finding key: finding-status-model-prose
