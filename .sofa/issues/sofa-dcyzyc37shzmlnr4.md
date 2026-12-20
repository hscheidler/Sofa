---
schema: 1
id: sofa-dcyzyc37shzmlnr4
title: Apply op.get('classifier_input_usd_per_token', 0) and…
type: chore
created: '2026-12-17T00:04:53Z'
author: sofa
source: null
external_ref: sofa:review-finding:d3796d52235e90b4d8e718960e4c552381b3825ae104b645fada76b02936ed7a
links:
- type: discovered-from
  target: sofa-0354d6a4a4ef693f293f8d673be1fb71
attachments: []
---

Independently found by the review of sofa-0354d6a4a4ef693f293f8d673be1fb71 (pull request #309) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/project_planner.py select_model deployments branch (elif slot in deployments) at head 4c0556f8
scenario: An operator configures classifier_deployments without pools.classification; internal-intake.separate-defects fans out over [model, *deployments]; the worker's slot names a deployment other than the planner model, so the select_model rebase keeps the planner op's input_usd_per_token/output_usd_per_token while the gateway bills the deployment flat-rate.
expected: A free classification route reserves no budget — the same guarantee classifier_op now applies to pooled members at head.
observed: The deployments route dict sets no rate keys, so the rebased op retains the planner's metered rates and gateway accounting reserves the classification request at planner prices until settle.
evidence: Head select_model: the pooled branch carries input/output_usd_per_token keys, the deployments branch does not; base d4c271e9 select_model behaved identically (no rate rebase), so the gap predates this change even though the function was rewritten.
suggested fix: Apply op.get('classifier_input_usd_per_token', 0) and op.get('classifier_output_usd_per_token', 0) to the deployments route in select_model, mirroring the pooled branch.
