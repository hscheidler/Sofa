---
schema: 1
id: sofa-0fced4a365ac18ce6fa64552274fa5eb
title: Consolidate duplicated verification and finding-policy rules across delivery,
  implement, and promote
type: task
created: '2026-12-25T12:01:08Z'
author: sofa
source: null
external_ref: sofa:task:sofa-0fced4a365ac18ce6fa64552274fa5eb
links:
- type: parent-child
  target: sofa-ulnzxvv5kuexxxbd
attachments: []
---

Work class: refactoring
Quality review: daily · review-component-design · component delivery · component level
Location: src/sofa/delivery.py:parse_verification; src/sofa/delivery.py:review_result; src/sofa/implement.py:Worker.verification_failures; src/sofa/promote.py:finding_status
Observed: Multiple consumers encode the same verification and finding invariants independently, and consumers cross module boundaries or duplicate aggregation logic to obtain a status decision.
Expected: One domain module or small set of value objects owns verification rows, verdict/status vocabularies, and finding open/addressed classification; delivery, implement, and promote consume that owner instead of re-deriving rules.
Evidence: The observations state that the row rule is consumed by the gate, failure lister, and unverifiable check; that `implement.Worker.verification_failures` “keeps the same shape” as `criterion_failures`; and that `review_result` imports `finding_status` from `.promote` mid-function while reimplementing open/addressed selection and ordering. Verdict and severity values are bare strings such as `LGTM`, `reject`, `blocked`, `sensors-intact`, and `sensors-touched` re-tested at scattered sites.
Suggested change: Introduce an owned verification/finding policy module with typed rows and enums, then make all consumers call its classifier/aggregator instead of duplicating status rules.
Impact: medium · Effort: l · Confidence: medium
Check/sensor: Run `python -m unittest tests.sofa.test_delivery_verify_parser_guard tests.sofa.test_delivery` and add a cross-consumer table test (`tests/sofa/test_delivery_policy_owner_guard.py`) asserting that check, failure listing, unverifiable, and implement paths agree on the same verdict rows.
Affected paths: src/sofa/delivery.py, src/sofa/implement.py, src/sofa/promote.py, tests/sofa/test_delivery_verify_parser_guard.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

The verification-row shape and review-finding status rules are reimplemented in several modules instead of being owned by one domain boundary. `parse_verification` builds rows consumed by the gate, failure lister, and unverifiable check, while the observations note `implement.Worker.verification_failures` keeps the same shape separately. Likewise `delivery.review_result` imports `finding_status` from promote mid-function and re-derives open/addressed aggregation and severity ordering. Changes to verdict vocabulary, row fields, or finding status require lockstep edits in multiple modules and can drift.
Finding key: delivery-duplicated-policy

Pinned intake evidence: {"expected":"One domain module or small set of value objects owns verification rows, verdict/status vocabularies, and finding open/addressed classification; delivery, implement, and promote consume that owner instead of re-deriving rules.","location":"src/sofa/delivery.py:parse_verification; src/sofa/delivery.py:review_result; src/sofa/implement.py:Worker.verification_failures; src/sofa/promote.py:finding_status","observed":"Multiple consumers encode the same verification and finding invariants independently, and consumers cross module boundaries or duplicate aggregation logic to obtain a status decision.","revision":"4cba72c01d72487de21a3fdb58eae37ba5e64285","scenario":"The verification-row shape and review-finding status rules are reimplemented in several modules instead of being owned by one domain boundary. `parse_verification` builds rows consumed by the gate, failure lister, and unverifiable check, while the observations note `implement.Worker.verification_failures` keeps the same shape separately. Likewise `delivery.review_result` imports `finding_status` from promote mid-function and re-derives open/addressed aggregation and severity ordering. Changes to verdict vocabulary, row fields, or finding status require lockstep edits in multiple modules and can drift.","sensor":"Run `python -m unittest tests.sofa.test_delivery_verify_parser_guard tests.sofa.test_delivery` and add a cross-consumer table test (`tests/sofa/test_delivery_policy_owner_guard.py`) asserting that check, failure listing, unverifiable, and implement paths agree on the same verdict rows."}
