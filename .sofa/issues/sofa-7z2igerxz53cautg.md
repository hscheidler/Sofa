---
schema: 1
id: sofa-7z2igerxz53cautg
title: Protected-test and pin edits are self-authorized by the model through scope_expansion,
  enforced only by prompt text
type: chore
created: '2026-12-21T06:58:47Z'
author: sofa
source: null
external_ref: sofa:quality-review:bdbc12c0f9b297a9dbe0b248f972a70d
links:
- type: duplicates
  target: sofa-ssiwkzgerllfapyh
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-input-handling · component delivery · function level
Location: src/sofa/delivery.py:DELIVERY_CONTRACTS / apply_scope_expansion
Observed: Path admission outside the trusted permitted set is decided by the untrusted reply itself: scope_expansion (a model-authored {path, reason} list) is written into m['touchpoints'] with no code path that classifies the declared path against the protected-test/pin inventory or routes it to a human gate. The 'never weaken an assertion' rule is prose in the prompt only.
Expected: The permitted write set is derived from trusted task data; any expansion into a path that holds a protected test, a pin, or a criterion-binding artifact is either refused in code or escalated to an open_decision/human gate with the declared reason recorded in the history, and the guard that a weakened assertion cannot be accepted is enforced by the acceptance check rather than by prompt text.
Evidence: DELIVERY_CONTRACTS['protect-tests'] states: "Editing an existing protected test or pin is allowed only when declared in scope_expansion ([{path, reason}]) and explained, and must never weaken or delete an assertion." DELIVERY_CONTRACTS['implement'] states: "Declare any needed path outside the permitted files in scope_expansion: an array of {path, reason} objects." Smell observation for apply_scope_expansion: it "mutates nested task metadata in place: m['touchpoints'], impl['scope_expansions'], and d['inputs']".
Suggested change: Introduce one admission function that takes (declared edits, declared scope_expansion, trusted touchpoints, protected inventory) and returns allowed paths or raises Refused; route any declared path that covers a protected test/pin through open_decision so a person, not the model, widens the scope, and persist the decision in delivery history.
Impact: high · Effort: m · Confidence: medium
Check/sensor: A unit test that drives a protect-tests/implement advance whose reply carries scope_expansion for a touchpoint that contains a declared guard case, asserting (a) m['touchpoints'] is unchanged without an approval decision, or (b) Refused/gate is raised. Complement with a grep gate: `grep -n "scope_expansion" src/sofa/delivery.py src/sofa/implement.py` must show a classification against the protected inventory next to the merge into touchpoints.
Affected paths: src/sofa/delivery.py, src/sofa/implement.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The implementer/protect-tests reply is the only source that decides which paths the model may edit. The contract tells the model it may widen its own permitted set by declaring scope_expansion entries, and nothing in the visible code turns that declaration into an approval; the declared paths are merged straight into the task's touchpoints. Because the same model both proposes the edit and supplies the justification, the rule that a protected test or pin 'must never weaken or delete an assertion' is a natural-language instruction rather than a control. A model that is mistaken, prompt-injected by repository content, or hostile can therefore edit the regression sensors the factory depends on.
Finding key: scope-expansion-self-authorization
