---
schema: 1
id: sofa-fgfeuxzvyv77hgsi
title: 'File an evidence-needed work item: measure the real bytes-per-token of…'
type: chore
created: '2026-12-16T14:05:18Z'
author: sofa
source: null
external_ref: sofa:review-finding:f08a78d5764f01c3e9bbeeed57f0fb6f6209d84a344099cb7f33aa73b62b4db7
links:
- type: discovered-from
  target: sofa-848a045f9a3382a827f76087bb6fe0c1
- type: duplicates
  target: sofa-zt3wz7z5aidgsumc
attachments: []
---

Independently found by the review of sofa-848a045f9a3382a827f76087bb6fe0c1 (pull request #272) and filed rather than fixed there.

severity: unknown
attribution: pre-existing-unrelated
location: src/diwan ledger reserve/settle semantics (source not examined) and the token-estimate ratio the runner caller already books since base 6369ae2; mirrored by the new copy at src/sofa/implement.py:37-55
scenario: An assembled implement prompt whose real bytes-per-token ratio is below 4 (code- or JSON-heavy bundles) makes actual provider input tokens exceed the booked token-estimate reservation; the ledger's response to that overspend on this path is unestablished.
expected: If the booked maximum is a hard ceiling (as the pre-existing runner-caller contract test test_provider_usage_above_the_booked_maximum_is_refused_not_resettled suggests), the booking must cover actual usage, or the ledger's overspend rule must be pinned as intentional.
observed: Not established: diwan source was not supplied or read, and the ratio is an approximation by design (documented 'about four bytes per token'); the same convention on the runner path settles end-to-end, including this task's own runner turns, so no overspend failure appears in the available evidence.
evidence: Pre-existing green GatewayContextContractTests cases pin the convention and the runner-side overspend refusal; suite green 1296/1296 at base and 1297/1297 at head; no diwan test module exists in the inventory and no diwan source was supplied, so the raw settle behavior cannot be confirmed from what was given.
suggested fix: File an evidence-needed work item: measure the real bytes-per-token of assembled implement prompts on a relevant workload and pin with a test whether diwan's settle tolerates or refuses actual usage above a token-estimate reservation; adjust the shared ratio only on that measurement.
