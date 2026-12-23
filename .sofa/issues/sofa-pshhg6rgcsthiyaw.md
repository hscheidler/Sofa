---
schema: 1
id: sofa-pshhg6rgcsthiyaw
title: Model binding and endpoint resolution bypass the gateway owner
type: chore
created: '2026-12-23T10:59:24Z'
author: sofa
source: null
external_ref: sofa:quality-review:1000cd0a357db7e912156789bcf7de64
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-access-control · component quality · component level
Location: src/sofa/quality.py:default_model_call
Observed: The quality scanner directly owns operator-binding lookup and HTTP request shaping; only transport is delegated to `gateway.local_json`.
Expected: One gateway/model-config owner should resolve the binding, validate allowed endpoints/providers, attach credentials and audit the call; the quality scanner should only supply the prompt and consume the completion.
Evidence: `default_model_call` imports `bound_models`, `load_workflow`, `local_file`, `project_models`, `read_json` and `state_dir` from `.project_config`, reads `state/operator.json`, assembles a request URL as `base.rstrip('/') + '/chat/completions'`, and retries by mutating the payload (`payload.pop("response_format")`).
Suggested change: Move model-binding resolution, endpoint construction and retry policy into the gateway/project-config owner; make `default_model_call` call a single authorized gateway API that takes the prompt and returns the completion.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: After refactoring, `rg -n "operator\\.json|chat/completions|bound_models|project_models" src/sofa/quality.py` should return no matches, and a unit test should assert an unapproved model base URL is rejected before any network call.
Affected paths: src/sofa/quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

`quality.default_model_call` resolves the operator model binding itself and constructs the chat-completions endpoint and payload instead of delegating to a single gateway/model-binding interface. This splits model-call authorization, endpoint validation and audit policy across `quality.py` and the gateway layer, so a changed workflow/model base can redirect project source and prompts outside the normal gateway path.
Finding key: quality-model-binding-bypass
