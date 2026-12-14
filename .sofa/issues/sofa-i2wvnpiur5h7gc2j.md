---
schema: 1
id: sofa-i2wvnpiur5h7gc2j
title: File separate work to define diwan guard/merge semantics for notes and metadata…
type: chore
created: '2026-12-13T10:10:56Z'
author: sofa
source: null
external_ref: sofa:review-finding:d8d4c605cf9f65d426ec2617a2da27fb33bdbbefe22d5c8a07c36e94d05aee51
links:
- type: discovered-from
  target: sofa-e6768c5d7df0f6e65fa5201b44bd18ae
attachments: []
---

Independently found by the review of sofa-e6768c5d7df0f6e65fa5201b44bd18ae (pull request #87) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/controller.py:309-315 (read-time notes RMW, base code; full metadata snapshot write, new); diwan Ledger.update contract
scenario: Another writer updates the same issue's metadata (e.g., research digest persistence) between failed_issue's row read and its update call
expected: Concurrent field updates are merged or guarded so no writer's fields are silently lost
observed: failed_issue builds a full metadata snapshot from the read-time row and appends to read-time notes; the supplied evidence does not show guard fields covering metadata or diwan merge semantics for metadata, so an interleaved metadata write can be overwritten. The notes RMW pattern is unchanged base code; this change extends the pattern to metadata.sofa.*
evidence: Static read of the diff; guard contents not visible in supplied sources; diwan update replace-vs-merge semantics not supplied; pre-existing notes RMW visible as context lines in the base
suggested fix: File separate work to define diwan guard/merge semantics for notes and metadata partial updates, or have failed_issue guard exactly the fields it rewrites. Predates this change
