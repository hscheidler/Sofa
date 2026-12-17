---
schema: 1
id: sofa-tezg377ihoffdkrf
title: 'File as its own diagnostics item: make defer_model''s reason text self-contained…'
type: chore
created: '2026-12-15T07:22:39Z'
author: sofa
source: null
external_ref: sofa:review-finding:800fedbbc70b0b36d293d0701d84882aeb9b5fc5f55e7c6ade998ad35c75e877
links:
- type: discovered-from
  target: sofa-f7e9b2ab802d64b9a53a2c4100114dc7
attachments: []
---

Independently found by the review of sofa-f7e9b2ab802d64b9a53a2c4100114dc7 (pull request #176) and filed rather than fixed there.

severity: trivial
attribution: pre-existing-unrelated
location: src/sofa/controller.py defer_model / controller.unavailable entries (base behavior; this diff deliberately preserves it)
scenario: One model slot is refused (e.g. HTTP 429) while another slot is tried or succeeds; an operator quotes the recorded deferral reason to diagnose why a step did not start.
expected: A deferral reason string names the model it belongs to, so it is self-contained when read outside the unavailable mapping.
observed: Per the guard's red record, advance() marks each model unavailable with a reason that never names the model; the model is identifiable only from the unavailable dict key. Head keeps this shape by task requirement (preserve the single-model 429 deferral).
evidence: Guard red description in the runner record for tests/sofa/test_controller_model_fallback.py ('a reason that never names the model'); C7 pass confirming defer_model is untouched; the new models.exhausted record names models only when every eligible model refuses.
suggested fix: File as its own diagnostics item: make defer_model's reason text self-contained (prefix the model name) or render key and reason together wherever unavailable entries are surfaced; do not change the preserved 429 deferral shape in this pull request.
