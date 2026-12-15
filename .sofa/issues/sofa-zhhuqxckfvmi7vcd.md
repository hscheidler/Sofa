---
schema: 1
id: sofa-zhhuqxckfvmi7vcd
title: Route residual 'did not apply' drops through the same rejected channel (append…
type: chore
created: '2026-12-13T22:45:34Z'
author: sofa
source: null
external_ref: sofa:review-finding:a67b829dac5a1e5344955f0446767f9b4a161f6559534cb400db44f1a5fa519b
links:
- type: discovered-from
  target: sofa-b404d1d3989c8a5264e270e25a5b2112
- type: duplicates
  target: sofa-pfsqe7pdfghz6x7o
attachments: []
---

Independently found by the review of sofa-b404d1d3989c8a5264e270e25a5b2112 (pull request #111) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/implement.py prove_guards residual stale block (head ~:727-733; base implement.py:671-677), unchanged by this diff
scenario: A pending guard whose mutation still textually matches (mutation_occurs True) but fails at apply stage in the worktree (e.g. ambiguous multi-match) returns proof='fail' with a 'did not apply' detail, so the rejected precheck does not fire and the residual stale condition drops the record — even when a rejected list was supplied, because only precheck rejections reach the channel. Expected: proof-failure evidence reaches a record or channel. Observed: silent continue, no record in proofs and none in rejected.
expected: none
observed: none
evidence: Static read: the inserted rejected branch only routes proof='rejected'; the retained 'if stale: continue' path (pending + proof='fail' + 'did not apply') discards the record without touching the rejected list. Behavior identical in base and head — this change neither caused nor worsened it (and mutation_occurs True makes the residual path rare). No executed proof covers it.
suggested fix: Route residual 'did not apply' drops through the same rejected channel (append the record with a distinguishing reason such as 'apply-failed') so ambiguous-apply failures are never silent.
