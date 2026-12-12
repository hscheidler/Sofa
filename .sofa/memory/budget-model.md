---
schema: 1
key: budget-model
created: '2026-12-12T07:38:34Z'
expires: null
status: active
source: []
links:
- architecture
- component-gateway
- component-ledger
supersedes: []
---

Two ceilings, because the provider key is shared by every consumer:

  Sofa's cap        soft_limit_usd / hard_limit_usd in operator.json, tracked by diwan's pool from Sofa's own
                    settled receipts.
  Provider ceiling  the OpenRouter key's remaining credit, read from GET /api/v1/key
                    (effective_budget.remaining_usd). It is an upper bound, not Sofa's money: other consumers
                    draw the same key.

Effective available = min(Sofa cap remaining, provider remaining). The provider is read on a cadence predicted
from the depletion rate (hourly when a day or more is left, every five minutes within an hour, else a minute),
cached for status/report. A ledger-vs-provider disagreement is handled by clamping to the provider (budget.diverged
is logged when the provider, not Sofa's cap, is the binding constraint); a 402 from the provider is read as
credit-exhausted, not a step failure.
