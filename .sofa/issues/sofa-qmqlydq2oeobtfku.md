---
schema: 1
id: sofa-qmqlydq2oeobtfku
title: Reduce over-mocked and duplicated delivery acceptance harnesses
type: chore
created: '2026-12-25T06:38:36Z'
author: sofa
source: null
external_ref: sofa:quality-review:cb43cd99381d591a0f4db9e857230d8a
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-test-evidence · component delivery · component level
Location: tests/sofa/test_delivery_accept_receipts.py:accept_log; tests/sofa/test_delivery_accept_replay.py:_Ledger
Observed: The tests can remain green while the real `Delivery` construction, ledger schema, or persistence wiring changes; failures may reflect fake-schema drift rather than delivery behavior.
Expected: Acceptance tests should exercise `Delivery.accept` through the documented construction seam and a real temporary ledger/store, with only model invocation and expensive external checks replaced by deterministic ports; ledger assertions should use its public API.
Evidence: The receipt harness patches collaborators such as `clean`, `files_at`, `criteria`, `inventory`, `checks_pass`, and `git`, constructs `object.__new__(Delivery)`, and hard-codes `state = Path("/ws")`. The replay test defines a `_Ledger` with a duplicated `CREATE TABLE deliveries(...)` DDL and a single `row` field, while other delivery tests use real `diwan.Ledger.create()` or `_RecordingLedger`.
Suggested change: Consolidate a shared acceptance fixture that constructs `Delivery.for_task`, uses a real temporary `diwan.Ledger`/store, and injects only deterministic gateway/check/transport ports. Replace duplicated ledger DDL and mock-call assertions with state assertions on returned task metadata, ledger receipts, and refusals.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: Run `python -m unittest tests.sofa.test_delivery_accept_receipts tests.sofa.test_delivery_accept_replay tests.sofa.test_delivery_construction_guard` after changing a constructor-required collaborator or ledger column through the real ledger API; integration tests should fail at the actual contract boundary rather than in a duplicated SQLite fixture.
Affected paths: tests/sofa/test_delivery_accept_receipts.py, tests/sofa/test_delivery_accept_replay.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

The acceptance tests replace most delivery collaborators and reimplement the ledger schema, so they primarily verify that the test double produces the expected calls rather than that delivery integrates with the real ledger/store contracts. Multiple harnesses duplicate different ledger fakes, increasing drift risk. Use the supported construction seam and real lightweight persistence where possible, stubbing only the model/gateway boundary.
Finding key: delivery-accept-harness-overmocked
