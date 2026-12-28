---
schema: 1
id: sofa-bnmudiiy45kszg5x
title: Remove signature probing and mutable review-head fallback in Promoter
type: chore
created: '2026-12-25T09:44:05Z'
author: sofa
source: null
external_ref: sofa:quality-review:1425700005103dcaa261388eec83fcb4
links:
- type: duplicates
  target: sofa-7lkhdivjdcpm4kwc
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-memory-concurrency · component delivery · class level
Location: src/sofa/promote.py:Promoter._accepts / file_followup
Observed: Revision head and probes are optional, discovered at runtime, and can come from mutable worker state.
Expected: Declare a required interface for perspective/scope/observation helpers that always receives the current head/probes; fail loudly on legacy signatures instead of using fallback state.
Evidence: Recorded evidence notes _accepts(select,'head'), _accepts(scope,'head'), and _accepts(observe,'head','probes') called four times in review, plus file_followup reading self._review_head/self._review_probes as fallback; the _accepts docstring explicitly preserves historical two/four-argument signatures.
Suggested change: Replace _accepts signature probing and mutable _review_head/_review_probes fallback with an explicit required keyword protocol for head and probes.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: Add a unit test in tests/sofa/test_delivery.py or promote tests with an old-signature helper and a changed _review_head, asserting Promoter refuses or uses only the explicitly supplied current head.
Affected paths: src/sofa/promote.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

Promoter probes callables with inspect.signature for head/probes support and falls back to mutable self._review_head/self._review_probes in file_followup. If an older helper or subclass is used, or review calls interleave, guard/finding work can be attributed to a previous head or probe set, weakening revision binding.
Finding key: promote-signature-probing-stale-head
