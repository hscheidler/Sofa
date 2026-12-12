---
schema: 1
key: component-gateway
created: '2026-12-12T07:38:34Z'
expires: null
status: active
source: []
links:
- architecture
- budget-model
supersedes: []
---

src/sofa/gateway.py - the metered model bridge and LiteLLM client (infer() enforces max_parallel_requests
and reads the authoritative receipt). gateway_admin.py - the machine-level LiteLLM gateway: one endpoint,
one OpenRouter key and one spend database per machine, shared by every Sofa instance. provider_budget.py -
the OpenRouter remaining credit read from GET https://openrouter.ai/api/v1/key.
