---
schema: 1
id: sofa-udvxilimcjtkyp6n
title: Make Delivery.accept's candidate-state contract explicit and validate preconditions
  with distinct refusals
type: chore
created: '2026-12-25T06:23:47Z'
author: sofa
source: null
external_ref: sofa:quality-review:081d2ee36bf764463f9f795691fe0b74
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-contract · component delivery · component level
Location: src/sofa/delivery.py:Delivery.accept
Observed: The legal input shape and sequencing are implicit in dotted dict access; distinct invalid states collapse into one refusal and missing done_criteria is silently mutated into existence.
Expected: A documented candidate/acceptance state object or validator with explicit required fields and named invariants, separate refusal reasons for each failed precondition, and no implicit repair of caller state.
Evidence: accept reads `task["metadata"]["sofa"]["delivery"]` sub-dicts including `protected`, `baseline`, `proofs`, `review["verdict"]`, `review["reports"]`, `verification["head"]`, and `criterion_records`, and calls `m.setdefault("done_criteria", [])`. A single `need(...)` combines proof presence, review verdict/head, verification head, executed records, and file-integrity equality into one refusal. tests/sofa/test_delivery_accept_receipts.py constructs this entire hand-built nested fixture to reach acceptance.
Suggested change: Extract a typed or explicitly validated DeliveryCandidate/acceptance-state view, validate fields before any side effect, emit distinct Refused reasons (or coded errors), and mutate state only through an explicit transition function.
Impact: high · Effort: l · Confidence: medium
Check/sensor: `python -m unittest tests.sofa.test_delivery_accept_receipts`; add a table-driven test for each precondition asserting a distinct refusal type/message and that a task missing `done_criteria` is not silently mutated.
Affected paths: src/sofa/delivery.py, tests/sofa/test_delivery_accept_receipts.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

Delivery.accept requires a large, undocumented nested task/state shape and collapses many independent preconditions into one opaque refusal. It also repairs missing durable state in place. Callers cannot reliably construct a valid candidate or determine which invariant failed, and a missing key can surface as a KeyError or an unrelated refusal.
Finding key: accept-implicit-state-contract
