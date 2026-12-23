---
schema: 1
id: sofa-bgrfygpl5niikui3
title: Replace positional completion/bridge parameter clumps with a keyword-only context
type: chore
created: '2026-12-22T23:31:58Z'
author: sofa
source: null
external_ref: sofa:quality-review:7ce072e9c39b672f1bb203e34039254e
links:
- type: duplicates
  target: sofa-tkmhdwu56bclvz4a
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-contract · component gateway · component level
Location: src/sofa/gateway.py:bridge and _completion
Observed: Multiple same-shaped dicts and callbacks are passed by position, and every new per-run knob requires coordinated edits in bridge, do_POST and _completion.
Expected: A CompletionContext/BridgeContext value object or keyword-only grouped options, with one place to add a run knob and no positional ambiguity.
Evidence: Smell observations record bridge(ledger, run, route, model, gateway, cap, *, record, source, deadline, final_reserve, tracker, memory, schema, validate, read_issue) and _completion(ledger, run, route, gateway, messages, output, source, record, state, deadline, final_reserve, tracker, memory, schema, validate, read_issue); do_POST forwards them positionally and tests/sofa/test_gateway_context.py calls _completion positionally.
Suggested change: Introduce a context dataclass carrying ledger, run, route, gateway, deadline, tracker, memory, schema, validate and read_issue; pass it as one argument and require keyword-only options for the remaining per-call values.
Impact: high · Effort: m · Confidence: high
Check/sensor: Add a signature guard asserting bridge/_completion expose only a small positional prefix and all run-scoped knobs are keyword-only; run tests/sofa/test_gateway_context.py.
Affected paths: src/sofa/gateway.py, tests/sofa/test_gateway_context.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

bridge and _completion thread 15-16 positional parameters through three call layers. A new per-run knob must be added to all three signatures and a swapped dict/callable can silently change behavior.
Finding key: completion-parameter-clump
