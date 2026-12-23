---
schema: 1
id: sofa-c5cbfbbac9f5732de2f36c5287dd0512
title: Model replies can widen their own write scope through scope_expansion with
  no independent gate
type: task
created: '2026-12-23T01:51:09Z'
author: sofa
source: null
external_ref: sofa:task:sofa-c5cbfbbac9f5732de2f36c5287dd0512
links:
- type: parent-child
  target: sofa-ssiwkzgerllfapyh
- type: blocks
  target: sofa-s6tup7q2yevibbr3
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-access-control · component delivery · component level
Location: src/sofa/delivery.py:apply_scope_expansion
Observed: A model-produced scope_expansion is applied without path validation, deny-list, or a recorded independent approver, so the reply that wants new write access grants it to itself.
Expected: scope_expansion is treated as untrusted input: schema- and path-validated against the repository root, denied for .git, CI/workflow and credential paths, and only applied to the permitted set after an independent verifier or human gate approves it; the approved expansion is persisted as an auditable record naming who approved which path.
Evidence: DELIVERY_CONTRACTS['implement']: "Declare any needed path outside the permitted files in scope_expansion: an array of {path, reason} objects." and protect-tests: "Editing an existing protected test or pin is allowed only when declared in scope_expansion ([{path, reason}]) and explained". apply_scope_expansion mutates m['touchpoints'], impl['scope_expansions'] and d['inputs'] in place (recorded object-responsibility/deficient-encapsulation evidence). The path-safety predicate exists only in implement.py's helpers (safe_path / citation_paths / mutation_occurs / _validate_noop_block), not on this admission path.
Suggested change: Route every scope_expansion record through one validated admission function (shared with implement.safe_path), refuse sensitive paths, record the expansion together with the approving gate/verifier id, and re-derive the permitted set from the stored, approved expansions rather than mutating touchpoints in place.
Impact: high · Effort: m · Confidence: medium
Check/sensor: New cases in tests/sofa/test_delivery.py calling apply_scope_expansion with '../../etc/passwd', '.git/config' and '.github/workflows/ci.yml' and asserting Refused, plus a Delivery._advance case where an implement reply expands to a sensitive path and the step refuses it until a gate decision exists (python -m unittest tests.sofa.test_delivery -v).
Affected paths: src/sofa/delivery.py, src/sofa/implement.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

delivery's per-step contracts invite the model to declare paths outside the permitted set, and apply_scope_expansion folds that declaration straight into the task's touchpoints and inputs. Nothing in the delivery path validates the declared path (absolute, '..', '.git', CI/workflow or credential files are all possible) and nothing records a verifier or operator approval before the widened scope takes effect. The permitted-file set is the main containment control on what an implemented change may touch; letting the same untrusted reply that produces the edits also produce the permission is a self-grant. A prompt-injected issue description, reviewer comment or model output can therefore authorise writes to CI config, packaging scripts or credential-bearing files inside the worktree that later get committed.
Finding key: scope-expansion-self-grant

Pinned intake evidence: {"expected":"scope_expansion is treated as untrusted input: schema- and path-validated against the repository root, denied for .git, CI/workflow and credential paths, and only applied to the permitted set after an independent verifier or human gate approves it; the approved expansion is persisted as an auditable record naming who approved which path.","location":"src/sofa/delivery.py:apply_scope_expansion","observed":"A model-produced scope_expansion is applied without path validation, deny-list, or a recorded independent approver, so the reply that wants new write access grants it to itself.","revision":"f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933","scenario":"delivery's per-step contracts invite the model to declare paths outside the permitted set, and apply_scope_expansion folds that declaration straight into the task's touchpoints and inputs. Nothing in the delivery path validates the declared path (absolute, '..', '.git', CI/workflow or credential files are all possible) and nothing records a verifier or operator approval before the widened scope takes effect. The permitted-file set is the main containment control on what an implemented change may touch; letting the same untrusted reply that produces the edits also produce the permission is a self-grant. A prompt-injected issue description, reviewer comment or model output can therefore authorise writes to CI config, packaging scripts or credential-bearing files inside the worktree that later get committed.","sensor":"New cases in tests/sofa/test_delivery.py calling apply_scope_expansion with '../../etc/passwd', '.git/config' and '.github/workflows/ci.yml' and asserting Refused, plus a Delivery._advance case where an implement reply expands to a sensitive path and the step refuses it until a gate decision exists (python -m unittest tests.sofa.test_delivery -v)."}
