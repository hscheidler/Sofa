---
schema: 1
id: sofa-d5jhce72uj6mh77t
title: Validate and sandbox model-emitted inspect_source commands at the gateway boundary
type: chore
created: '2026-12-22T23:56:24Z'
author: sofa
source: null
external_ref: sofa:quality-review:36ae13887e503763103b3b2838552276
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-input-handling · component gateway · function level
Location: src/sofa/gateway.py:_completion
Observed: Model-controlled command string is JSON-parsed and forwarded by name-based dispatch; the gateway does not visibly validate allowed command syntax or reject unexpected arguments.
Expected: Strict JSON schema validation per tool name, an allowlist or structured parser for inspect_source commands, rejection of shell metacharacters and extra fields, and sandbox/read-only enforcement inside research.inspect.
Evidence: tests/sofa/test_gateway_context.py:tool_round builds function arguments `{"command": "echo sofa-guard-probe"}` for tool name inspect_source. The recorded dispatch path maps tool names to inspect_source/search_issues/read_memory/read_issue and calls research.inspect for the inspect branch; no command allowlist or per-tool argument validation is visible in the gateway.
Suggested change: Validate each model-emitted tool call against a gateway-owned schema and command allowlist before dispatch, fail closed on unexpected fields or shell metacharacters, and ensure the research inspection helper enforces the same boundary in a sandbox.
Impact: high · Effort: m · Confidence: medium
Check/sensor: Add a gateway context test where tool_calls arguments contain `echo ok; rm -rf /` or a non-allowlisted executable and assert no inspect call is made or the call is refused; separately verify research.inspect rejects unsafe commands.
Affected paths: src/sofa/gateway.py, tests/sofa/test_gateway_context.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The gateway dispatches model-emitted tool calls into research helpers. The context test supplies an arbitrary shell command through inspect_source arguments, while the gateway dispatch path only resolves the tool name. Work item and repository text reaching the model are untrusted, so prompt injection can request commands on the credential-holding side. Even if research.inspect enforces a sandbox, the gateway has no visible argument schema or refusal path for invalid tool calls.
Finding key: gateway-tool-call-command-validation
