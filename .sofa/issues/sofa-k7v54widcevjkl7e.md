---
schema: 1
id: sofa-k7v54widcevjkl7e
title: Obtain the operator-confirmed OpenRouter list price for…
type: chore
created: '2026-12-15T15:04:22Z'
author: sofa
source: null
external_ref: sofa:review-finding:c0c694fc70e9c5e7d60b920e8c21432c861b30e7436ae7aee97add6fae99f0af
links:
- type: discovered-from
  target: sofa-ddfd100c0490c8539c8c82f6c9033616
- type: blocks
  target: sofa-ylcpqdhbe7q5nfr2
- type: blocks
  target: sofa-fsjwdyg25v2hlitq
- type: blocks
  target: sofa-6m3icioqyvw3sofg
attachments: []
---

Independently found by the review of sofa-ddfd100c0490c8539c8c82f6c9033616 (pull request #222) and filed rather than fixed there.

severity: unknown
attribution: pre-existing-unrelated
location: config/gateway/strata.yaml deepseek block (input_cost_per_token, output_cost_per_token, max_price), ~lines 27-44
scenario: An operator routes a deepseek-v4.1-flash-1017 request: the ledger reserves and settles at the declared rate (openrouter_rates reads input_cost_per_token/output_cost_per_token) and routing refuses any request priced above max_price. The declared rate and cap cannot be validated against the model's real OpenRouter list price because no confirmed figure exists — the only prior figure ($0.045/$0.25) was unsourced and this change removed it.
expected: Per design rule C2: cap == declared rate ×1e6 (pinned by this change, holds) AND both above the operator-confirmed list price — the second half needs a confirmed price that does not exist.
observed: Equality half holds and is now guarded by three independent cases; the list-price half is unconfirmed. This change documents the gap in the catalog comment ('The list price was NOT re-derived with this change ... Re-derive rate and cap together when the operator confirms the real price') and the implementer routed price confirmation to intake as its own item; numbers were kept at the status quo rather than inventing or re-sourcing a price.
evidence: Diff comment in strata.yaml deepseek block; tests/sofa/test_gateway_deepseek_headroom.py docstring ('no operator-confirmed OpenRouter figure exists for this route'); implementer verification decided-field (operator supplied no confirmed list price, routed to intake); task C2 text; guard proofs showing the equality rule and status-quo pins bite under mutation.
suggested fix: Obtain the operator-confirmed OpenRouter list price for deepseek-v4.1-flash-1017; if it differs from 0.05/0.30 per million, re-derive input_cost_per_token, output_cost_per_token and max_price together preserving cap == declared rate ×1e6 on both sides, update the block comment to state the confirmed figure, and re-pin the guards. Until then the equality pin already catches silent drift in either direction.
