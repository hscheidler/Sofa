---
schema: 1
id: sofa-ydc6ulw4jtmjfwjq
title: Split gateway._completion into cohesive request-planning, context, ledger,
  and tool-dispatch collaborators
type: chore
created: '2026-12-22T23:16:56Z'
author: sofa
source: null
external_ref: sofa:quality-review:272d68ad84bf98498d5ca9c827744603
links:
- type: duplicates
  target: sofa-7wparv3c72jipg6b
attachments: []
---

Work class: refactoring
Quality review: daily · review-component-design · component gateway · component level
Location: src/sofa/gateway.py:_completion
Observed: One function owns at least six change axes and threads 13-15 collaborators positionally; a new run-scoped dependency must be added to _completion, bridge, and do_POST.
Expected: A small set of cohesive units behind a declared RunContext boundary; _completion only sequences request planning, ledger accounting, tool execution, and final-answer validation.
Evidence: The function spans route validation, prompt construction, per-round timing, compaction, ledger booking/settlement, corrective retries, tool dispatch, and state mutation. Its signature has 16 parameters: ledger, run, route, gateway, messages, output, source, record, state, deadline, final_reserve, tracker, memory, schema, validate, read_issue. The same collaborator clump is threaded through bridge and Handler.do_POST.
Suggested change: Introduce RunContext for ledger/run/route/tool collaborators; extract compact_request_context(), book_and_settle(), dispatch_tool_calls(), and validate_final_answer(); reduce _completion to a short sequencer.
Impact: high · Effort: xl · Confidence: high
Check/sensor: Existing contract suite: python -m unittest discover -s tests/sofa -p 'test_gateway_context.py'; add focused unit tests for extracted compactor/tool-dispatcher/ledger-booking units and keep the suite green.
Affected paths: src/sofa/gateway.py, tests/sofa/test_gateway_context.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The central completion path is a single orchestration function that owns route validation, prompt construction, per-round timing, context compaction, ledger booking/settlement, corrective retries, tool dispatch, final-answer validation, and shared-state mutation. Every new per-run dependency must be threaded through _completion, bridge, and do_POST. Introduce a RunContext and separate collaborators so each concern has one change driver and can be tested directly.
Finding key: gateway-completion-monolith
