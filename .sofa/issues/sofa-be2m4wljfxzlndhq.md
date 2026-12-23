---
schema: 1
id: sofa-be2m4wljfxzlndhq
title: Factor the repeated compaction-run harness and raw-bound recomputation in test_gateway_context
type: chore
created: '2026-12-22T23:45:16Z'
author: sofa
source: null
external_ref: sofa:quality-review:13940fe44ebf1fdeb5e5f0a2ce0e4492
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-readability · component gateway · file level
Location: tests/sofa/test_gateway_context.py:GatewayContextContractTests
Observed: A reader must diff five near-identical setup blocks and three copies of the bound formula to know what each test actually varies; one copy drifting produces confusing red/green asymmetries.
Expected: One shared harness helper parameterizes the calibration delta/script, and the raw-bound calculation exists once so the tests assert behavior rather than re-implement production arithmetic.
Evidence: Recorded observation: 'Five methods repeat the same ~18-line two-phase pattern: run start_step with context_tokens 10**9 and a mocked sofa.research.inspect side_effect list, capture "context = ledger.requests[1][\"bound\"] + 256 + <delta>", then re-run prepare/start_step with that context and the same side_effect list. Only <delta> (100, 100, 2000, 100, 1) and the inspect bodies differ; no shared calibration helper exists'; and 'The raw-bound formula … is re-implemented three times; even the comment admits the mirroring ("A case that recomputes raw to check what the ledger booked must mirror that formula exactly").'
Suggested change: Add a `_compacted_run(self, delta, inspect_bodies)` helper on GatewayContextContractTests returning (ledger, gateway, raw, context) and a `_raw_bound(messages, tools)` helper mirroring the gateway formula; rewrite the five compaction tests to use them.
Impact: medium · Effort: m · Confidence: high
Check/sensor: `python -m unittest tests.sofa.test_gateway_context`; then an inspection check that GatewayContextContractTests contains one helper calling _completion twice and a single expression computing `raw`.
Affected paths: tests/sofa/test_gateway_context.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Five compaction tests repeat the same ~18-line two-phase setup (start_step with context_tokens 10**9 and a mocked sofa.research.inspect side_effect list, capture `context = ledger.requests[1]['bound'] + 256 + <delta>`, re-run prepare/start_step with that context and the same side_effect list), differing only in the delta (100/100/2000/100/1) and inspect bodies. Separately, the raw-bound formula is re-implemented three times with an inline comment admitting the mirroring must stay exact. Each copy makes a reader re-derive whether a change landed in the harness or the assertion, and a drift between copies produces divergent failure signals. Extract a `compact_run(delta, script)` helper and a single raw-bound helper (or import the gateway's own helper) used by all three cases.
Finding key: gateway-context-test-harness
