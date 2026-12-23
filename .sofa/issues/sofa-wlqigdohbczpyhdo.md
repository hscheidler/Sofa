---
schema: 1
id: sofa-wlqigdohbczpyhdo
title: Split gateway._completion into named stages and collapse its 16-parameter signature
type: chore
created: '2026-12-22T23:42:46Z'
author: sofa
source: null
external_ref: sofa:quality-review:1c685097f0a2998ca52f4871ff61672a
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-readability · component gateway · file level
Location: src/sofa/gateway.py:_completion
Observed: One function carries route validation, prompt construction, per-round timing, compaction, ledger booking/settlement, retries and tool dispatch with deep nesting and a 16-positional-argument contract; a reader cannot isolate any single stage without reading the whole body.
Expected: Each stage is a named function or method whose signature states its inputs; the orchestration loop reads as a short sequence of stage calls, and adding a per-run knob touches one context type rather than three signatures.
Evidence: Recorded observation: '_completion is a single ~170-line function that inlines the research instruction prompt (~15 lines of prose), the ledger guard for source inspection, the token-window/threshold loop, compaction fallbacks, ledger booking and settlement, the structured tool-call dispatch loop over inspect_source / search_issues / read_memory / read_issue, and the corrective final-answer re-ask' with signature '(ledger, run, route, gateway, messages, output, source, record, state, deadline, final_reserve, tracker, memory, schema, validate, read_issue)'; the outer `while True` nests timing ifs, an inner while over _drop_oldest_blurb_line/_shrink_latest_round, try/except blocks, a finish_reason branch, and a for loop over tool calls with try/except Refused.
Suggested change: Introduce a RunContext dataclass holding ledger, run, route, gateway, deadline, source, record, tracker, memory, schema, validate, read_issue; extract _build_research_prompt, _compact_if_needed, _dispatch_tool_calls, and _ask_final_answer helpers so _completion keeps only the loop order.
Impact: high · Effort: l · Confidence: high
Check/sensor: python -m unittest tests.sofa.test_gateway_context; then a complexity check (e.g. `python -m radon cc -s src/sofa/gateway.py` or an AST scan asserting max nesting depth/functions length for `_completion`) shows the function shortened below the current ~170 lines and cap-16 signature.
Affected paths: src/sofa/gateway.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

_completion is the comprehension bottleneck of the component: a reader must follow one ~170-line function that builds the research prompt, enforces the ledger guard, computes token windows, compacts context, books/settles ledger requests, dispatches four tools, re-asks for a valid final answer, and mutates shared state. Its 16-parameter signature (also mirrored in bridge's 15) makes every new per-run knob a cross-signature edit. Extract stages (prompt build, context compaction, one research round, tool dispatch, final-answer validation) as named helpers and pass a small run-context object instead of a positional clump.
Finding key: gateway-completion-monolith
