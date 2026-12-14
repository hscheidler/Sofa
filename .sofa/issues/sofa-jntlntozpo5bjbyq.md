---
schema: 1
id: sofa-jntlntozpo5bjbyq
title: Give the verifier route headroom above its list price so routing is not blocked
type: chore
created: '2026-12-13T14:50:50Z'
author: sofa
source: null
external_ref: null
links: []
attachments: []
---

# Give the verifier route headroom above its list price so routing is not blocked

The verifier model `z-ai/glm-5.3-flash` intermittently returns a gateway 404
`litellm.NotFoundError: OpenRouterException - No endpoints found that satisfy the max price for this request`,
with `provider_specific_fields.metadata.failed_routing_step = "Filter by Max Price"` (46 endpoints → 44 tier
endpoints → 0 after the price filter). The routing cap has no headroom: it equals the route's declared price.

- `config/gateway/strata.yaml:43-56` — glm-5.3-flash sets `input_cost_per_token: 4.0e-8`,
  `output_cost_per_token: 8.0e-8` and `max_price: {prompt: 0.04, completion: 0.08}`, i.e. the cap equals the
  declared list price exactly.
- The sibling route documents the correct convention and follows it: `deepseek/deepseek-v4.1-flash-1017` uses
  `max_price: {prompt: 0.05, completion: 0.30}` for list `$0.045/$0.25` — *"keep just above the model's list
  price so routing is capped but not blocked when the provider's price rises"*. glm has no such margin, so
  whenever the cheapest live endpoint is at or above the declared price, every endpoint is filtered out and the
  request 404s before inference.

Observed this session: 13 `model.deferred` events were this routing 404 (plus a few 429/5xx). The step now
defers rather than failing (no retry charged), but an item can still accumulate deferrals and be **held for
inspection** — `sofa-f7ef89cefbb320d7320f5c902a28a9bb` and `sofa-r5p7xudlrjadfbzo` were both held after
*"held after 6 deferrals"* while the model was unavailable, which blames the item for a model-route problem.

Fix: give the glm route the same margin its sibling documents (raise `input_cost_per_token` /
`output_cost_per_token` and `max_price` together so a reservation still covers the settled cost), e.g. cap just
above the model's real list price.

Apply: the routing cap is enforced by the running LiteLLM proxy, which reads its materialized config
(`$SOFA_GATEWAY_HOME/litellm.yaml`, built from the installed catalog by `sofa gateway up`). The catalog edit is
inert until the gateway is restarted: `sofa gateway down && sofa gateway up`. The live config confirms the glm cap is exactly the catalog's (`0.04/0.08`), so the edit is inert until
the gateway is restarted.

Acceptance: with a live endpoint at the model's list price, a request to the glm route is served rather than
returning the "No endpoints found that satisfy the max price" 404; the route's cap is strictly above its
declared per-token rate.
