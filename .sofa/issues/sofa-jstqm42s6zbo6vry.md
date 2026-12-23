---
schema: 1
id: sofa-jstqm42s6zbo6vry
title: Provide structured model_call requests instead of parsing prompt prose
type: chore
created: '2026-12-23T10:42:22Z'
author: sofa
source: null
external_ref: sofa:quality-review:831da7c07a104b276d0abe6bb690e42c
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-consumer-fit · component quality · component level
Location: src/sofa/quality.py:scan_project/discover_components/default_model_call; tests/sofa/test_quality.py:smell_model
Observed: The callback contract is prose-only and implicit; any prompt wording change breaks consumer routing and no structured task metadata is available.
Expected: Pass a structured request object (kind, family, scope, files/components) or separate grouping/smell callbacks with a documented response schema; keep the prompt as a payload field.
Evidence: `smell_model` in tests routes with `if "grouping the files" in prompt:` and extracts `prompt.split("Smell family: ", 1)[1]...` and `prompt.split("Scope: ", 1)[1]...`; `group_reply` returns `{"components": ...}` while smell calls return `{"observations": ...}`.
Suggested change: Introduce a small request/response protocol (e.g., `ModelRequest(kind, family, scope, prompt, files)`), validate/parse responses centrally, and adapt `default_model_call` and test fakes to it.
Impact: high · Effort: m · Confidence: high
Check/sensor: Update the test fake to dispatch on `request.kind`/`request.family`/`request.scope`; add a test that changes prompt wording and still asserts grouping vs smell routing.
Affected paths: src/sofa/quality.py, tests/sofa/test_quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Consumers supplied via model_call receive only a raw prompt string, so they must infer whether the call is component grouping or a smell scan and parse family/scope from English text; the expected response shape also changes by prompt kind. This makes alternate model adapters, caching, logging, and tests brittle.
Finding key: quality-model-call-structured-request
