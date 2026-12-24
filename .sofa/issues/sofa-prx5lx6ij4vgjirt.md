---
schema: 1
id: sofa-prx5lx6ij4vgjirt
title: Provider-reported request cost lives only in memory before settlement
type: chore
created: '2026-12-22T23:30:30Z'
author: sofa
source: null
external_ref: sofa:quality-review:e78149863e0ea857b04d33cbfbd54076
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-data-durability · component gateway · class level
Location: src/sofa/gateway.py:LiteLLM.reported_costs
Observed: The authoritative cost figure used for ledger settlement is not durable across a gateway restart or crash between inference and settlement.
Expected: The reported cost is written through to the durable ledger/store before `infer()` returns, or settlement is performed synchronously so no crash window exists.
Evidence: `self.reported_costs: dict[str, float] = {}` is initialized in `LiteLLM.__init__` with the comment: "Provider-reported request cost keyed by request id: concurrent completions on one gateway cannot overwrite each other's figure before settlement reads it." The map is not persisted; `_completion` books with `ledger.begin_request` and settles later, so the read-after-infer path depends on process-local state.
Suggested change: Persist the provider cost keyed by request id through the ledger interface at inference time, or settle the request inside `infer()` so the cost cannot be lost.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: Add a test that runs `infer()` with a fake gateway, simulates a restart before settlement, and asserts the reported cost is recoverable; static check: `grep -n 'reported_costs' src/sofa/gateway.py`.
Affected paths: src/sofa/gateway.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

`LiteLLM` stores authoritative provider costs in a process-local dict keyed by request id, explicitly for later settlement. If the gateway process restarts or crashes after `infer()` returns and before the ledger settles, that cost is gone; the ledger must fall back to an estimate and can under- or over-book spend.
Finding key: litellm-reported-cost-memory
