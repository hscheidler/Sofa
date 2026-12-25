---
schema: 1
id: sofa-5o6ddcfgquns6fn5
title: No documented owner for the step-name vocabulary shared by delivery.py, implement.py
  and promote.py
type: chore
created: '2026-12-21T06:47:48Z'
author: sofa
source: null
external_ref: sofa:quality-review:243c4a533b40f708cef75ee58cc0a472
links:
- type: duplicates
  target: sofa-cpzmcmozfre2wsbj
attachments: []
---

Work class: refactoring
Quality review: daily · review-documentation · component delivery · component level
Location: src/sofa/delivery.py:DELIVERY_CONTRACTS; src/sofa/implement.py:STEP_KEYS/MODEL/VERIFY; src/sofa/promote.py:REVIEW/MERGE/CONFLICT
Observed: Three concurrent step vocabularies with no documented owner; the only documented derivation rationale is inside the private helpers _graph_steps/_model_steps, not at the level a consumer reads.
Expected: A documented, single-source step vocabulary (graph steps + contract text + cursor names), with the module docstrings stating which table is authoritative and what must be updated together; ideally the literal tables derived from the graph rather than restated.
Evidence: delivery.py DELIVERY_CONTRACTS is keyed by literals "related-tasks", "risk-audit", "reproduce", "protect-tests", "implement", "referee", "merge-conflict". implement.py builds MODEL = _model_steps("implement"), VALIDATE_MODEL = _model_steps("validate-and-merge"), ORDER/CURSORS from _graph_steps (profile-driven) while STEP_KEYS is a literal dict; VERIFY is a literal frozenset. promote.py declares REVIEW = "adversarial-review", MERGE = "merge", CONFLICT = "merge-conflict" locally and imports QUEUE from .implement. No docstring in any of the three states the relationship between these tables.
Suggested change: Document the derivation chain in implement.py's module docstring and in DELIVERY_CONTRACTS/promote cursors, and add a check (or module-level assertion) that contract/step tables match the profile graph.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: grep -n 'DELIVERY_CONTRACTS\|STEP_KEYS\|^REVIEW\|^MERGE\|^CONFLICT\|^VERIFY' src/sofa/*.py; a test asserting set(DELIVERY_CONTRACTS) / set(STEP_KEYS) cover the profile graph steps would then detect drift.
Affected paths: src/sofa/delivery.py, src/sofa/implement.py, src/sofa/promote.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Step identity is the component's core shared vocabulary, yet it is declared independently in three modules with no docstring or comment stating which declaration is authoritative or how they must stay in sync: DELIVERY_CONTRACTS in delivery.py, STEP_KEYS/MODEL/VERIFY in implement.py (the last two derived from the on-disk profile graph at import), and REVIEW/MERGE/CONFLICT in promote.py, while promote imports QUEUE from implement. freeze_delivery and _advance branch on the same strings. A maintainer adding or renaming a step cannot tell from the code or docs where the contract lives. Document the derivation (profile graph -> implement.MODEL/VERIFY -> delivery.DELIVERY_CONTRACTS prompt text -> promote cursors) and ideally derive the local tables from one source.
Finding key: step-vocabulary-ownership-undocumented
