---
schema: 1
id: sofa-wplk5wfhevr746dg
title: 'New work item: at the advance() call site pass a rejected list and route each…'
type: chore
created: '2026-12-13T22:45:27Z'
author: sofa
source: null
external_ref: sofa:review-finding:7b5012a207294ebd7fc321db8713926f2e1d025f930d0b2ba18ee11396d41f14
links:
- type: discovered-from
  target: sofa-b404d1d3989c8a5264e270e25a5b2112
- type: blocks
  target: sofa-nvjqs2wbuz3xlhfc
attachments: []
---

Independently found by the review of sofa-b404d1d3989c8a5264e270e25a5b2112 (pull request #111) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/implement.py - the advance() call site of prove_guards(tree, m), unchanged by this change; new prove_guards(..., rejected=None) parameter
scenario: A declared guard's mutation.old is absent from the head tree. For a pending guard, base already dropped the record with no trace; for a non-pending guard, base kept a proof='fail' record in the returned proofs, while head - with the call site still passing no list - discards the rejected record entirely.
expected: Rejections reach protection: the caller supplies a rejected list and routes each record (reason='stale-old') to protection, so no guard loses its proof without a legible trace.
observed: The mechanism exists and is fully tested, but the sole caller still calls prove_guards(tree, m); rejected defaults to None, so every rejected record is computed and then discarded at the call site. Net visibility for the designed pending case is unchanged (base also dropped it); the rare non-pending drift case loses the proof='fail' record base kept. The change equips the channel; the wiring is the remaining pre-existing gap, so this is filed as its own item and does not hold this PR.
evidence: Diff: prove_guards gains rejected=None and appends only when the list is not None; the promise 'existing advance() call prove_guards(tree, m) still valid' confirms the call site is unchanged; both new tests pass a list, so the rejected=None discard path is exercised only in production. Suite green 646/646 at head a20ad68a. Downstream consumption of the proofs list was not readable (source not supplied), so impact is static reasoning from the diff and the promise.
suggested fix: New work item: at the advance() call site pass a rejected list and route each record (reason='stale-old') to protection - or make prove_guards fail closed when a guard is rejected and no list was supplied.
