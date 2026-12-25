---
schema: 1
id: sofa-fy3g472j2niwfd2r
title: provider_budget.credential raises a bare KeyError when OPENROUTER_API_KEY is
  absent from the env file
type: chore
created: '2026-12-22T23:50:37Z'
author: sofa
source: null
external_ref: sofa:quality-review:6061a266b1ebf1fb76ce00c5678fe794
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-error-handling · component gateway · function level
Location: src/sofa/provider_budget.py:credential
Observed: A misconfigured env file missing the key crashes with KeyError instead of the Refused error contract used everywhere else in the module.
Expected: Missing OPENROUTER_API_KEY is reported as Refused with a message naming the env file/key, consistent with from_gateway and remaining.
Evidence: `return gateway_admin.read_env_file(binding["env_file"])["OPENROUTER_API_KEY"]` with no membership check, next to from_gateway's `if not binding.get("env_file"): raise Refused(...)` and remaining's `except (OSError, ValueError) as exc: raise Refused(...) from exc`.
Suggested change: Read the env dict, check for OPENROUTER_API_KEY, and raise Refused('the gateway env file carries no OPENROUTER_API_KEY: ...') when absent, mirroring from_gateway's validation.
Impact: medium · Effort: s · Confidence: high
Check/sensor: Unit test with a temp env file lacking OPENROUTER_API_KEY and a binding whose env_file points at it; assert Refused. Run `python -m unittest tests.sofa.test_provider_budget`.
Affected paths: src/sofa/provider_budget.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

from_gateway wraps a missing env_file in a Refused, and remaining wraps transport failures in Refused, but credential indexes the parsed env dict directly, so a machine gateway env file that omits OPENROUTER_API_KEY raises an unwrapped KeyError from another module's parser. Callers that catch Refused to report 'provider budget unavailable' will instead get an unexpected exception traceback.
Finding key: provider-budget-credential-keyerror
