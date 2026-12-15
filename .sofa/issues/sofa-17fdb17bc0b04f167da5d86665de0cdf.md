---
schema: 1
id: sofa-17fdb17bc0b04f167da5d86665de0cdf
title: Enforce the cap-above-rate headroom invariant across every gateway catalog
  block
type: task
created: '2026-12-14T14:59:33Z'
author: sofa
source: null
external_ref: sofa:task:sofa-17fdb17bc0b04f167da5d86665de0cdf
links:
- type: discovered-from
  target: sofa-ve5ec4ibu23xegn4
- type: validates
  target: sofa-9c052d553de0a0466ade7072280ea658
- type: validates
  target: sofa-820370984347ba640a927be9ad2f8950
- type: validates
  target: sofa-4438f62fd362aadec1195c13b49700dc
attachments: []
---

Quote of gap 2: "guard test pins values per block, no shared invariant walking all strata blocks; zero-headroom blocks outside pin list pass silently (planner route missed while verifier fixed)". Same task also covers gap 1: "strata.yaml deepseek block carries no machine-readable list price field; cap-above-list-price half of invariant untestable from repo output alone". Add one catalog-validation function in src/sofa/project_config.py (beside gateway_rows/openrouter_rates, :66-79) that walks every `openrouter/` block and refuses when max_price.prompt <= input_cost_per_token*1e6 or max_price.completion <= output_cost_per_token*1e6, naming alias and both numbers. Add a numeric `list_price_per_million` field to each openrouter block in config/gateway/strata.yaml (deepseek :35-37, glm :48-55) and refuse when max_price <= list price, so the list-price half stops living in a comment. Wire the check where catalog rows are already read (openrouter_rates, classifier_deployments, gateway_admin.build_config). Do NOT fix the deepseek values here; the defect fix chooses raise-vs-document. Cost: one extra dict read per catalog load, config-load only, off the inference hot path.
