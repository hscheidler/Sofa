---
schema: 1
id: sofa-ceebfabc358d02d5f3557fa37c25a0bc
title: Hoist mirror ledger-without-binding refusal above the interview
type: task
created: '2026-12-14T00:45:52Z'
author: sofa
source: null
external_ref: sofa:task:sofa-ceebfabc358d02d5f3557fa37c25a0bc
links:
- type: parent-child
  target: sofa-k5f3cecz7tnmlgzh
- type: validates
  target: sofa-da7f13e391bf49696b38cdc8e20103d7
- type: validates
  target: sofa-e7184042f467c8725156f33dc6000a83
- type: validates
  target: sofa-a6345102f3a3526e8d4f682986e378f7
- type: validates
  target: sofa-5e21537186820ddb00742800eb4df454
- type: blocks
  target: sofa-7a2e87191895f8270c8a74f0a0ddc03e
- type: blocks
  target: sofa-7rtym4pj7s35jr4j
attachments: []
---

In src/sofa/project_config.py initialize_config, extend the hoisted pair check: when `.sofa/ledger.db` exists and the state_dir `operator.json` is absent, raise a mirror refusal before the workflow prompt and before any gateway/model/owner/budget prompt. Use the parallel text agreed for the paired invariant (provisional: "ledger exists but operator binding is missing; restore it before running"; the item records the :524 mirror refusal as unverified, so record the chosen text in the commit message). Keep the existing binding-without-ledger text byte-identical. No write_json or Ledger.create on refusal. Extend tests/sofa/test_project_config_pair_order.py with PairPreconditionOrderTest.test_ledger_without_binding_refuses_before_prompts: create .sofa/ledger.db via `Ledger.create`, leave state_dir without operator.json, patch `sofa.project_config.prompt` to record, call `initialize_config(repo, "sofa")`, assert the mirror ValueError and `seen_prompts == []` and no project.json/operator.json written. Re-run the accepted-init and rerun tests in tests/sofa/test_profile.py unchanged.
