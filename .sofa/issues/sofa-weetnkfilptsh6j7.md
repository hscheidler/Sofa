---
schema: 1
id: sofa-weetnkfilptsh6j7
title: 'File a diagnostics work item: carry the offending field/rule with the refusal…'
type: chore
created: '2026-12-14T09:27:54Z'
author: sofa
source: null
external_ref: sofa:review-finding:94904c0d81a21d45c57d796b540bfd50a24792328e714d4a11d3f4b8ff707572
links:
- type: discovered-from
  target: sofa-c26bef31259b7385b3996cc85b68ed20
attachments: []
---

Independently found by the review of sofa-c26bef31259b7385b3996cc85b68ed20 (pull request #137) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/research.py search() — every raise site uses Refused('invalid search_issues arguments') (base behavior with four causes; head extends the cause set to enum, negative/non-int window, charset, length caps)
scenario: A model step sends an invalid argument — closed:'both', a 129-character label, a negative closed_within_seconds — and must decide what to resend.
expected: A diagnostics contract: the refusal tells the caller which argument or rule failed so the next attempt corrects it (project minor vocabulary: 'missing diagnostic').
observed: Every refusal carries the identical generic message; with six parameters and now roughly ten refusal causes the model can only retry blind. Pre-existing on base (same single message, four causes); this change widens the cause set but did not create it, so it cannot hold this pull request.
evidence: Base and head hunks of src/sofa/research.py: all raise sites share one message string; the refusal string is a pinned project invariant (verify-step handover), so any fix must extend, not replace, it.
suggested fix: File a diagnostics work item: carry the offending field/rule with the refusal (a detail attribute, or a suffix appended after the pinned 'invalid search_issues arguments' prefix) without weakening the pinned refusal string or the guard assertions.
