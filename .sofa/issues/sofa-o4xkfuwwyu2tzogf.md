---
schema: 1
id: sofa-o4xkfuwwyu2tzogf
title: Fall back to another configured model on a provider error or rate limit
type: chore
created: '2026-12-12T14:47:23Z'
author: sofa
source: null
external_ref: null
links:
- type: blocks
  target: sofa-i5fqdgwm7pevfzyu
attachments: []
---

Requirement 474: "On a provider error or rate limit, the Coordinator falls back to another configured model." Today a provider error or rate limit only defers the current model: the step is not dispatched while that model is unavailable (bounded deferrals), and the whole project waits even when another configured model could run the step. This was visible overnight when the local classifier returned intermittent HTTP 429 and 502 and every intake item stalled behind that one model instead of running on another approved route.

Implement per-step fallback across the operator's approved model inventory (the litellm gateway catalog at the gateway endpoint). When the routed model returns a provider error or rate limit, select another configured model eligible for the step and retry the step there, recording which model ran and its cost. Respect the existing constraints: the ledger's model-independence rule (a verifier step must run on a model independent of its implementer), the per-provider/per-model concurrency and token budgets, and the operator's approved aliases. A step that has exhausted every eligible model should defer with a named reason rather than silently waiting on one.
