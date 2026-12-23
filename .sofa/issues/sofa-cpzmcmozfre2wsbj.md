---
schema: 1
id: sofa-cpzmcmozfre2wsbj
title: Consolidate the string-keyed step vocabulary and its scattered dispatch ladders
type: chore
created: '2026-12-21T06:51:15Z'
author: sofa
source: null
external_ref: sofa:quality-review:5134f4065356a3d16ab8075a28ed131d
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-readability · component delivery · file level
Location: src/sofa/delivery.py:Delivery._advance / freeze_delivery; src/sofa/implement.py:validate_model_output / Worker.route; src/sofa/promote.py:Promoter.validate
Observed: The same step names are re-spelled in DELIVERY_CONTRACTS, STEP_KEYS, MODEL, VERIFY, VALIDATE_MODEL and in five separate dispatch sites; nothing in the code states the whole set once.
Expected: One declarative step table that owns the vocabulary and the per-step hooks, with dispatch sites looking a step up rather than re-testing literals.
Evidence: _advance branches on `step == "closed-successful"`, `if step == "related-tasks"`, `elif step == "protect-tests"`, `elif step == "implement"`; freeze_delivery maps step names with `"validate-and-merge" if step in ("adversarial-review", "merge-conflict", "risk-audit") else "internal-defect" if step == "reproduce" else "implement"`; implement.validate_model_output is a ~14-branch ladder over the same names; Worker.route branches on `step in VERIFY` and `step == "merge-conflict"`; promote.Promoter.validate dispatches on `step == "risk-audit" | REVIEW | MERGE | CONFLICT` and re-raises `Refused("not a validate-and-merge cursor: " + repr(step))`.
Suggested change: Introduce a step registry (mapping step name -> {process, mechanism, contract, validator, route}) in one module and replace the equality chains in _advance, freeze_delivery, validate_model_output, Worker.route and Promoter.validate with registry lookups, using explicit errors for unknown steps.
Impact: high · Effort: l · Confidence: high
Check/sensor: python -m unittest tests.sofa.delivery_conformance tests.sofa.test_delivery (workflow end-to-end); grep for `step == "` in src/sofa to confirm branch sites collapse to a lookup
Affected paths: src/sofa/delivery.py, src/sofa/implement.py, src/sofa/promote.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Step identity is a bare string, and behaviour for the same vocabulary is selected by independent if/elif ladders and conditional expressions in at least three modules. A reader cannot learn from one place which steps exist, which are model steps, which need validation or routing, and which prompt contract applies; adding or renaming a step means finding several separate branch sites. A single step table (name -> contract, mechanism, validator, router, process) would make the vocabulary navigable.
Finding key: delivery-step-vocabulary-scatter
