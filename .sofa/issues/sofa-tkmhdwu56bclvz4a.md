---
schema: 1
id: sofa-tkmhdwu56bclvz4a
title: Replace the completion parameter clump with a request/context object
type: chore
created: '2026-12-22T23:34:12Z'
author: sofa
source: null
external_ref: sofa:quality-review:d02d592996142f95f0f402463129c974
links:
- type: duplicates
  target: sofa-wlqigdohbczpyhdo
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-consumer-fit · component gateway · component level
Location: src/sofa/gateway.py:bridge/_completion signatures
Observed: The public-ish completion entry point is a long positional signature whose parameters are a data clump spread across bridge, do_POST, _completion, and tests. Adding or reordering a collaborator is a shotgun edit and easy to mis-bind.
Expected: A named CompletionRequest/context carries the run, route, ledger, recorder, deadline, reserves, tracker, memory, schema, and validators; bridge passes one object and optional knobs are keyword-only with defaults.
Evidence: bridge takes 15 parameters (ledger, run, route, model, gateway, cap, record, source, deadline, final_reserve, tracker, memory, schema, validate, read_issue); _completion takes 16 parameters including ledger, run, route, gateway, messages, output, source, record, state, deadline, final_reserve, tracker, memory, schema, validate, read_issue. tests/sofa/test_gateway_context.py:start_step calls _completion positionally with this sequence.
Suggested change: Introduce a small dataclass for the completion call context and make bridge, Handler.do_POST, _completion, and test helpers accept it instead of parallel positional arguments.
Impact: high · Effort: m · Confidence: high
Check/sensor: Refactor one caller at a time and verify with `python -m unittest tests.sofa.test_gateway_context tests.sofa.test_gateway_optimizer`; add a test constructing the request object so field wiring is explicit.
Affected paths: src/sofa/gateway.py, tests/sofa/test_gateway_context.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

bridge and _completion thread the same 13-16 collaborators through every layer. A new per-run knob must be added to bridge, Handler.do_POST, _completion, and test helpers, and callers must remember positional ordering.
Finding key: gateway-completion-request-clump
