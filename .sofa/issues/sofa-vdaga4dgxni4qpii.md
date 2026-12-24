---
schema: 1
id: sofa-vdaga4dgxni4qpii
title: SUPPORT check_verification conflates contradicted records with missing evidence,
  so accept's refusal names the wrong cause
type: chore
created: '2026-12-21T06:55:12Z'
author: sofa
source: null
external_ref: sofa:quality-review:1e85255a6a709a15f69c0af07f27c69a
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-error-handling · component delivery · function level
Location: src/sofa/delivery.py:check_verification / Delivery.accept
Observed: One failure class (a verdict the executed run contradicts) is signalled as a plain False, and accept converts it into the missing-evidence refusal text, losing which criterion and record caused it.
Expected: check_verification returns or raises a single, cause-carrying result (e.g. Refused naming criterion id + record exit) so every call site reports the same, correct reason; accept's refusal then distinguishes missing evidence from a contradicted run.
Evidence: tests/sofa/test_delivery_records.py documents "An executed record with a nonzero exit contradicts ``pass`` and ``unverifiable`` verdicts (the gate returns False, never Refused)"; tests/sofa/test_delivery.py requires `Refused` for `check_verification({"integrity": ...})` and pins the message "missing independent verification, protected sensor or LGTM on this candidate" inside accept; tests/sofa/test_delivery_accept_receipts.py pins that accept gates on `check_verification(d["verification"], criteria(m["done_criteria"]` under that message.
Suggested change: Give the contradicted-record path its own named refusal (carrying criterion id and record exit) instead of a bare False, and update _advance/accept to key routing on the refusal kind rather than on falsiness.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: Feed accept a stored verify-done reply whose criterion is `pass` with an executed nonzero-exit record and assert the refusal message names the criterion and the contradiction (today the message reports missing independent verification).
Affected paths: src/sofa/delivery.py, tests/sofa/test_delivery.py, tests/sofa/test_delivery_records.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The verification gate has two different failure signals for the same class of bad input: a reply with missing load-bearing fields raises Refused, while a verdict contradicted by an executed nonzero-exit record returns False with no cause. _advance routes the False to correct/park, but accept gates the candidate on the same call and reports the existing "missing independent verification, protected sensor or LGTM" message, so a recorded contradiction is reported to the operator as absent evidence and the specific criterion is never named.
Finding key: check-verification-mixed-failure-signal
