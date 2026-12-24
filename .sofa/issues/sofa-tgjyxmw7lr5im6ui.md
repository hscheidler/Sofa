---
schema: 1
id: sofa-tgjyxmw7lr5im6ui
title: Move model binding and gateway request shaping out of quality.default_model_call
type: chore
created: '2026-12-23T10:30:12Z'
author: sofa
source: null
external_ref: sofa:quality-review:7d45ade9ecc077c3366b19531c14d578
links:
- type: duplicates
  target: sofa-pshhg6rgcsthiyaw
attachments: []
---

Work class: refactoring
Quality review: daily · review-component-design · component quality · component level
Location: src/sofa/quality.py:default_model_call
Observed: Quality owns model-binding resolution and HTTP payload/retry semantics instead of calling one owning interface.
Expected: One project-config/gateway interface resolves the operator/model binding and builds/retries the request; quality supplies only the prompt and consumes a model-call callable.
Evidence: Function-local imports of bound_models, load_workflow, local_file, project_models, read_json and state_dir; direct `read_json(local_file(state, 'operator.json'))`; URL `base.rstrip('/') + '/chat/completions'`; payload mutation `payload.pop('response_format')` on HTTPError; chained dict extraction with three exception types.
Suggested change: Extract operator/model binding and chat request/retry logic into the gateway or project_config module, expose a small `make_model_call(...)` interface, and have quality.default_model_call delegate to it.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: python -m unittest tests.sofa.test_quality.QualityScanTests; add a test that injects a fake model-call boundary and asserts quality does not import project_config state helpers.
Affected paths: src/sofa/quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

default_model_call imports six symbols from .project_config, personally reads state/operator.json, resolves bound_models/model/workflow, assembles the chat-completions URL and payload, and retries HTTP 400/422 by deleting response_format. It returns a call(prompt) closure with five nested levels and three exception fallbacks. This duplicates project-config state layout and gateway request-contract knowledge in the quality scanner, so gateway/project-config changes can break quality independently.
Finding key: quality-model-call-boundary
