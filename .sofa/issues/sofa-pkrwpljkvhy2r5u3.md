---
schema: 1
id: sofa-pkrwpljkvhy2r5u3
title: 'No public accessor for delivery state or step: consumers drive the workflow
  with literal step names and read the metadata dict by key'
type: chore
created: '2026-12-21T06:45:05Z'
author: sofa
source: null
external_ref: sofa:quality-review:0cb570a48f1bbe26b75ace41862dc196
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-consumer-fit · component delivery · component level
Location: src/sofa/delivery.py:Delivery._advance / Delivery.claim
Observed: Consumers can only learn the workflow by copying its string constants and the shape of a private dict; the source itself is the interface.
Expected: Delivery exposes a typed view of one delivery (current step, next step, round, open findings, stored evidence) and a single step table that _advance, freeze_delivery and the contracts read, so consumers ask for state instead of decoding metadata.
Evidence: tests/sofa/delivery_conformance.py drives a workflow by literal name and asserts state by subscripting nested dicts: def advance(step, output=None, **kw): self.assertEqual(meta()["next_step"], step) ... advance("related-tasks", ...), advance("protect-tests", ...), advance("implement", ...); meta() returns store.issue(iid)["metadata"]["sofa"], and other assertions read meta()['delivery']['round']. tests/sofa/test_delivery_records_guards.py slices _advance source by step markers: _branch('step == "check-build"', 'step == "verify-done"'). _advance elsewhere branches with if step == "closed-successful" / if step == "related-tasks" / elif step == "protect-tests" / elif step == "implement", and freeze_delivery re-encodes the same names in another conditional.
Suggested change: Introduce one step table (name -> contract, process, successor) used by DELIVERY_CONTRACTS, _advance dispatch and freeze_delivery, and add a Delivery.state_of(task) returning a typed record (step, next_step, round, head/base, open findings, criterion records) that consumers and tests read instead of subscripting metadata['sofa']['delivery'].
Impact: high · Effort: l · Confidence: high
Check/sensor: New/reworked tests: drive a delivery using only accessor calls (worker.current_step(iid) / worker.delivery_state(iid)) with no literal step string and no ['delivery'] subscript; mutation test renames a step in the table and the consumer test still passes because it never spells the name.
Affected paths: src/sofa/delivery.py, tests/sofa/delivery_conformance.py, tests/sofa/test_delivery_records_guards.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The step vocabulary lives in several places inside delivery (DELIVERY_CONTRACTS, the if/elif chain in _advance, the conditional in freeze_delivery) and the delivery state lives in task['metadata']['sofa']['delivery'] with string keys. A consumer that wants to advance a task or inspect where it is must already know the ordered step names and the dict layout; there is no query saying 'what step is next' or 'what does this delivery currently hold'. Every consumer therefore duplicates the vocabulary, and a step rename or reordering breaks them silently.
Finding key: delivery-state-accessor
