---
schema: 1
id: sofa-uzqdvsdpiucixcnl
title: 'Bound concurrent adversarial reviews: the perspective fan-out over-subscribes
  the verifier route'
type: chore
created: '2026-12-14T14:41:23Z'
author: sofa
source: null
external_ref: null
links:
- type: blocks
  target: sofa-2rtrmdvkz5zwmy47
attachments: []
---

# Bound concurrent adversarial reviews: the perspective fan-out over-subscribes the verifier route

## Observed

Seven `validate-and-merge.adversarial-review` steps ran at once (15 active steps this period), each fanning out
one turn per review perspective (`reviewers_cap_from` risk/severity, up to 8). That is up to ~50 simultaneous
calls on the single verifier alias `z-ai/glm-5.3-flash`, whose gateway route allows 8
(`max_parallel_requests`). The surplus queues behind the route cap and turns time out:

- `sofa-ce7875cda`: `validate-and-merge.adversarial-review` failed with `TimeoutError: timed out` ~20 times over
  ~13 hours (`steps/step-nn8iczuh.jsonl` and the 2026-12-13 rotated logs) and then held for inspection.
- `sofa-7e160c0`/others show the same review timeouts.

The controller's `per_project` cap counts *steps*, not the model calls a review fans out, so it does not bound
the verifier route; the route cap silently absorbs the excess as queueing and timeouts.

## Expected

A bound on simultaneous reviews (or on verifier-route calls) so the perspective fan-out stays within the
verifier route's capacity - a review waits rather than timeouts. The profile already declares
`concurrency.per_provider` and `per_resource`; the review is the step that needs the bound.

## Acceptance

With N reviews eligible and the verifier route able to serve M concurrent calls, the scheduler admits reviews so
that concurrent verifier calls stay <= M; reviews beyond that wait instead of timing out, and no review is held
for repeated `TimeoutError`.
