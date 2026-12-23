---
schema: 1
id: sofa-p3pfcexwfr32si7w
title: Workflow steps are bare strings dispatched by independent if/elif chains with
  different failure behaviour per module
type: chore
created: '2026-12-21T06:41:51Z'
author: sofa
source: null
external_ref: sofa:quality-review:dc08e002631579446c98ab038bda55d1
links:
- type: duplicates
  target: sofa-cpzmcmozfre2wsbj
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-contract · component delivery · component level
Location: src/sofa/delivery.py:_advance / DELIVERY_CONTRACTS / freeze_delivery; src/sofa/implement.py:STEP_KEYS, MODEL, VERIFY; src/sofa/promote.py:Promoter.validate
Observed: Step identity is a primitive string repeated in at least seven places, dispatch is repeated string comparison, and an unknown cursor is diagnosed in one module but has no visible named refusal in delivery's branch chain (file truncated, default branch unverified).
Expected: One declared step table that owns each step's contract, mechanism and behaviour, with a single validated entry point so an unknown step is refused by name everywhere and adding a step is one edit.
Evidence: _advance branches with `if step == "closed-successful"`, `if step == "related-tasks"`, `elif step == "protect-tests"`, `elif step == "implement"`; freeze_delivery re-encodes the same vocabulary as `"validate-and-merge" if step in ("adversarial-review", "merge-conflict", "risk-audit") else "internal-defect" if step == "reproduce" else "implement"`; implement.py duplicates it in STEP_KEYS/MODEL/VERIFY built from _model_steps/_graph_steps; promote.Promoter.validate ends with `raise Refused("not a validate-and-merge cursor: " + repr(step))`.
Suggested change: Introduce a StepSpec/registry keyed by step name holding the contract text, required reply keys, mechanism and the handler method; build DELIVERY_CONTRACTS, STEP_KEYS, MODEL/VERIFY and the _advance dispatch from it, and refuse an unknown step in one place.
Impact: high · Effort: l · Confidence: medium
Check/sensor: New test iterating src/sofa/implement.py's ORDER/CURSORS and asserting every step has a DELIVERY_CONTRACTS entry and a dispatch target, plus a case asserting an unknown step raises a named refusal (not a silent fall-through): python -m unittest tests.sofa.test_delivery tests.sofa.test_delivery_records.
Affected paths: src/sofa/delivery.py, src/sofa/implement.py, src/sofa/promote.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

A step name is the primary API key for delivery, implement and promote, but there is no single registry: prompt contracts live in DELIVERY_CONTRACTS, expected reply keys in implement.STEP_KEYS, model steps in implement.MODEL, verification steps in implement.VERIFY, review dispatch in Promoter.validate and behaviour in Delivery._advance. A new or renamed step must be threaded through every site, and the failure mode for an unknown step differs: promote.validate refuses by name, while the delivery branch chain has no visible default handler. Expected: one step registry (name -> contract keys, mechanism, dispatch callable) validated at claim time and consumed by all three modules.
Finding key: step-vocabulary-no-registry
