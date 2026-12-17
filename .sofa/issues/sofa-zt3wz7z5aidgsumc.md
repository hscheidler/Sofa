---
schema: 1
id: sofa-zt3wz7z5aidgsumc
title: 'File one measurement item: on live implement turns compare ledger-settled
  input…'
type: chore
created: '2026-12-16T14:05:39Z'
author: sofa
source: null
external_ref: sofa:review-finding:e035b8735bf342b01eb46be9e74d9bf694f62eaa3a5609af382ddef32294e8bc
links:
- type: discovered-from
  target: sofa-848a045f9a3382a827f76087bb6fe0c1
attachments: []
---

Independently found by the review of sofa-848a045f9a3382a827f76087bb6fe0c1 (pull request #272) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/implement.py:37-55 (token_estimate, adopted by the booking call at :788) and the settle contract it feeds; the same 4:1 seam already meters the runner booking path
scenario: An implement request whose assembled prompt tokenizes denser than four bytes per token (punctuation-, code- or CJK-heavy content) fits the byte bound, but its actual input token count exceeds the booked max_input = ceil(bytes/4); the ledger refuses to settle usage above the booked maximum instead of re-settling, leaving the request unsettled for the retry/retire machinery.
expected: The booked token maximum conservatively bounds the actual token count of every prompt within the byte bound, so a settled request never exceeds its booking.
observed: Booking is a fixed ceil(bytes/4) estimate with no measurement of the real byte-to-token ratio on implement-path prompts; over-usage is contained fail-closed by the pre-existing settle refusal rather than by an accurate booking.
evidence: tests.sofa.test_gateway_context.GatewayContextContractTests.test_provider_usage_above_the_booked_maximum_is_refused_not_resettled (green in the head inventory) names the refusal containment; no ratio measurement exists in the supplied evidence; the runner path has booked this same seam since before the change (test_begin_request_books_the_token_estimate_not_raw_bytes, green) on similar prompt content without observed settle-refusal churn, which bounds occurrence to occasional token-dense content - a nearby metric, not a direct measurement of implement prompts.
suggested fix: File one measurement item: on live implement turns compare ledger-settled input tokens against token_estimate(assembled bytes); if the measured bytes-per-token is systematically below four, adjust the booking ratio, otherwise close the item as validated.
