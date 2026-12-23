---
schema: 1
id: sofa-7wparv3c72jipg6b
title: Break _completion and bridge into named units with a request context
type: chore
created: '2026-12-22T23:24:43Z'
author: sofa
source: null
external_ref: sofa:quality-review:797d4c427531cafeff14361de28ba733
links:
- type: duplicates
  target: sofa-wlqigdohbczpyhdo
attachments: []
---

Work class: refactoring
Quality review: daily · review-state-resources · component gateway · component level
Location: src/sofa/gateway.py:_completion
Observed: One test unit covers many state transitions; adding a per-run knob requires touching multiple long signatures.
Expected: A RunRequest/CompletionContext value object plus small functions for admission, research loop, tool dispatch, and settlement.
Evidence: Signature: ledger, run, route, gateway, messages, output, source, record, state, deadline, final_reserve, tracker, memory, schema, validate, read_issue. Smell observation records that the function spans route validation, prompt construction, per-round timing, context compaction, ledger booking/settlement, corrective-answer retries, tool-call validation/dispatch, and state mutation. bridge(ledger, run, route, model, gateway, cap, *, record, source, deadline, final_reserve, tracker, memory, schema, validate, read_issue) forwards 13 of them.
Suggested change: Introduce a dataclass request context; extract _admit_request, _research_round, _dispatch_tool_calls, _settle_request, and _ask_final_answer.
Impact: high · Effort: l · Confidence: high
Check/sensor: python -m unittest tests.sofa.test_gateway_context plus new unit tests for each extracted step; assert _completion's signature shrinks and bridge no longer forwards a long positional clump.
Affected paths: src/sofa/gateway.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

_completion is about 170 lines with 16 positional parameters and combines route validation, prompt construction, timing, context compaction, ledger booking/settlement, tool dispatch, corrective re-ask, and state mutation. bridge has 15 parameters and forwards 13 of them. The same collaborator clump is threaded through multiple signatures.
Finding key: completion-orchestration
