---
schema: 1
id: sofa-lhmaqs54yto533sa
title: 'Model pools: bind models by role, provider-agnostic'
type: chore
created: '2026-12-14T08:03:21Z'
author: sofa
source: null
external_ref: null
links: []
attachments: []
---

# Model pools: bind models by role, provider-agnostic

## Observed

Roles are bound to a **gateway route alias** that couples a role to one provider:
- `operator.json` names `model` (implementer), `verifier_model`, `classifier_model` as gateway aliases
  (`deepseek/deepseek-v4.1-flash-1017`, `z-ai/glm-5.3-flash`, `strata`), and `project_planner` maps a step to the
  alias (`op["classifier_model"]`, `project_planner.py:147-149`).
- `config/gateway/strata.yaml` is a flat `model_list` where each alias hard-codes one upstream and its provider
  (`openrouter/...`, `openai/...` + `api_base`), plus per-alias price/parallel/timeout.
- So the role and the provider are the same object: moving the classification role from the local qwen host to
  OpenRouter meant editing the `strata` route **and** the profile guards that had pinned it as local
  (report provider normalisation, gateway-admin local rebase, price-headroom, preflight, model timing).

## Expected

Four **model pools**, each a role, each referencing one or more models; a model declares which provider serves
it; a pool never names a provider:

- `classification`, `decision`, `implementation`, `verification` (the pre-existing `strata` /
  `deepseek…` / `glm…` aliases become pool members, not bindings);
- a pool may hold **several** models (for fallback, for a cheaper path, or for the independent-verifier rule);
- the operator binds **pools** (implementer = the `implementation` pool, verifier = the `verification` pool,
  classifier = the `classification` pool); `decision` covers the planning/assess steps;
- a model entry names its provider + provider-specific params (base url, key ref, price, routing cap,
  parallelism) so a pool is provider-agnostic and swapping the classifier's host is a membership edit, not a
  route-plus-guards edit.

## Gap

One alias = one role = one provider spreads provider concerns across the role binding, the gateway catalogue and
several catalogue guards. It also blocks a pool with more than one member, which is what the independence rule
and cost/fallback routing want.

## Acceptance

- `config/models/` (or equivalent) declares models with their provider and a pool -> [models] map; the four pools
  exist.
- The operator binding names pools; `operator.json` carries pool selections, not provider-specific aliases.
- A test proves a pool can hold two models from different providers and that a step resolves to the pool, not to
  a provider alias. Moving a role between providers is a membership change with no guard edits.
