---
schema: 1
id: sofa-oj75btufkanii5zp
title: Step vocabulary and per-step behaviour are duplicated across delivery.py and
  implement.py
type: chore
created: '2026-12-21T06:34:48Z'
author: sofa
source: null
external_ref: sofa:quality-review:93069b5d2458722bb7cfa62515608a62
links:
- type: duplicates
  target: sofa-cpzmcmozfre2wsbj
attachments: []
---

Work class: refactoring
Quality review: daily · review-component-design · component delivery · component level
Location: src/sofa/delivery.py:DELIVERY_CONTRACTS,freeze_delivery,_advance; src/sofa/implement.py:STEP_KEYS,validate_model_output,Worker.route
Observed: One concept (a step) has no single definition; its contract text, prompt keys, validation, routing and branch behaviour live in at least three files keyed by repeated string literals.
Expected: A single step registry/dispatch object per process graph that owns the step's contract text, answer keys, validator, router and handler, so a new step is one declaration.
Evidence: delivery.py: `"validate-and-merge" if step in ("adversarial-review", "merge-conflict", "risk-audit") else "internal-defect" if step == "reproduce" else "implement"` in freeze_delivery; _advance's step if/elif chain. implement.py: validate_model_output dispatches on step names in a ~14-branch if/elif; Worker.route branches on `step in VERIFY` and separately on `step == "merge-conflict"`; STEP_KEYS, MODEL, VERIFY are keyed by the same strings. promote.py re-dispatches on `step == "risk-audit" | REVIEW | MERGE | CONFLICT`.
Suggested change: Introduce a Step contract registry built from the process graph (name, contract text, expected keys, validator, route policy, handler) and have DELIVERY_CONTRACTS, STEP_KEYS, validate_model_output, Worker.route and _advance read from it instead of switching on strings.
Impact: high · Effort: l · Confidence: high
Check/sensor: grep -rn 'step == "\|STEP_KEYS\|DELIVERY_CONTRACTS' src/sofa/delivery.py src/sofa/implement.py src/sofa/promote.py; python -m unittest tests.sofa.test_delivery tests.sofa.delivery_conformance
Affected paths: src/sofa/delivery.py, src/sofa/implement.py, src/sofa/promote.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Step names are bare strings repeated across DELIVERY_CONTRACTS, freeze_delivery, _advance, accept, gate, STEP_KEYS, MODEL/VERIFY, validate_model_output's if/elif ladder and Worker.route. Adding or renaming a step means editing several scattered branch sites in two modules, with no single owner of a step's contract, prompt, validation and routing.
Finding key: step-taxonomy-duplication
