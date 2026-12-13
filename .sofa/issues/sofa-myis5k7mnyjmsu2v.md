---
schema: 1
id: sofa-myis5k7mnyjmsu2v
title: Produce a guard proof for every criterion and reject a mutation old text that
  no longer matches head
type: chore
created: '2026-12-13T09:49:51Z'
author: sofa
source: null
external_ref: null
links:
- type: blocks
  target: sofa-uzjoiv6cq22kqbw7
attachments: []
---

# Produce a guard proof for every criterion and reject a mutation old text that no longer matches head

Review/verify rounds repeatedly lack the executed guard proof for a criterion, and the guard's declared
mutation `old` text drifts off head, so the proof is stale and cannot be trusted.

Retro evidence: "An executed C2 guard_proofs entry — exactly what the previous round specified — was again
absent" · "A guard_proofs entry for C2 plus a corrected guards[C2].mutation whose old text matches head
(src/sofa/tasklist.py:53-54); a runner-side check that a guard's old text matches head before a proof record is
accepted" · "The refreshed C2 evidence still cites tasklist.py:24 and 25-26 — head lines belonging to
_priority" · "Runner hook that applies each guard mutation, runs the named case, and reverts automatically, so
proof is evidence not instruction."

Fix: the runner executes each guard's mutation and records a proof for every criterion; before a proof is
accepted it verifies the mutation `old` string still occurs in head (rejecting a stale one with a clear reason
rather than recording it). Acceptance: every criterion has a `guard_proofs` record whose `old` matches head, and
a stale `old` fails loudly.
