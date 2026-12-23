---
schema: 1
id: sofa-peainksblysky62d
title: Gateway state-location documentation covers only the gateway home; provider_budget
  persists project-scoped state without any owner/path statement
type: chore
created: '2026-12-22T23:37:21Z'
author: sofa
source: null
external_ref: sofa:quality-review:7c9ed737bd7f726567ebe18f1bce65f4
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-documentation · component gateway · component level
Location: src/sofa/gateway_admin.py:module docstring vs src/sofa/provider_budget.py:cache_path
Observed: The only documented state location is the machine gateway home, while a second gateway-owned artifact is persisted under the project state directory with no docstring naming its path, owner or refresh contract.
Expected: Each persisted gateway artifact documents its scope (machine vs per-project), its path, its writer and its permitted readers, so the two scopes are not presented as one.
Evidence: gateway_admin docstring: "State lives under ``$SOFA_GATEWAY_HOME`` (default ``$XDG_STATE_HOME/sofa/gateway``); point it at a host-shared path when more than one container must reach the same gateway." and "one process, one OpenRouter key, one spend database — shared by every Sofa instance on the host". provider_budget.cache_path(repo) returns state_dir(repo) / "provider-budget.json" (project state dir, per repo) with 0o700 dir creation and temp-file + os.replace; cached() docstring only says "The last budget the controller read, or None. Status and report read this, never the network."
Suggested change: Extend the provider_budget module or cache_path/remember docstrings to state that the budget cache is per-project state under state_dir(repo), written atomically by the controller and read by status/report; and qualify the gateway_admin docstring: machine state (config, binding, env file, spend DB) lives under $SOFA_GATEWAY_HOME, while per-project budget metadata lives in the project state dir.
Impact: medium · Effort: s · Confidence: medium
Check/sensor: `grep -n 'SOFA_GATEWAY_HOME\|state_dir\|provider-budget.json' src/sofa/gateway_admin.py src/sofa/provider_budget.py` and `python -c 'from sofa import provider_budget; print(provider_budget.cache_path("/tmp/p"))'`, compared with the admin docstring's state sentence.
Affected paths: src/sofa/gateway_admin.py, src/sofa/provider_budget.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The admin module docstring tells operators all gateway state lives under $SOFA_GATEWAY_HOME and that the gateway is machine-scoped, but the provider budget cache is written into the per-repo project state directory. Neither module documents which artifact belongs to which scope or who may read it, so an operator debugging a budget value cannot tell whether to look at machine state or project state.
Finding key: gateway-state-location-docs
