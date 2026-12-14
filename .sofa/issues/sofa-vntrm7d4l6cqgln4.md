---
schema: 1
id: sofa-vntrm7d4l6cqgln4
title: Resolve a waiting decision when its item is closed or has left human-gate
type: chore
created: '2026-12-13T23:26:42Z'
author: sofa
source: null
external_ref: null
links: []
attachments: []
---

# Resolve a waiting decision when its item is closed or has left human-gate

## Observed

A waiting decision is only cleared by answering it (`decide`) or by its deadline (`tick`). Nothing clears it when
its waiter is **closed** or is **advanced past** `human-gate` by another path, and the native gate it owns stays
open. Two live cases:

- `sofa-nk2gmhtqflw5ee2l` was closed as `superseded`, but kept the `sofa:waiting` label, its waiting decision and
  its open native gate `sofa-gf3sci5cwcv4mtzs`. Because the report counts `sofa:waiting` labels
  (`report.py:285`), a closed item was reported as a human gate: the header read `human-gate 2` when only one
  gate was live.
- `sofa-prrwsyxjvdv3fmzj` advanced to `next_step=define-done` (its classify re-ask had been answered/forwarded),
  yet its waiting decision and open native gate `sofa-b43yuuxybpohyte5` remained — and an open native gate
  blocks its own waiter (`test_open_gate_blocks_readiness_until_it_closes`), so the item was blocked by a gate
  nobody needed to answer.

## Expected

An item that is closed, or whose `next_step` has left `human-gate`, has no waiting decision: the decision is
recorded terminal (`superseded`/`denied`/`expired`) and its native gate is closed, keeping the invariant
`recovery.py:288` audits — *gate open if and only if `decision.state == "waiting"`*. The report's human-gate
count then equals the number of live questions.

## Gap

The decision/gate pair is a small state machine with no inverse of `open_decision`: the close path and any
forward-past-`human-gate` path must each remember to unwind it, and when one does not, the count is wrong and
the item can block itself. Requirement 4a's Inbox and the reconcile-on-launch work (`sofa-dlr2g4hy4gusqyqs`,
`sofa-xh34uzyjkjjo2isn`) surface gates but do not state this invariant repair.

## Acceptance

- Closing a gated item (or advancing its `next_step` off `human-gate`) leaves no `sofa:waiting` label and no open
  native gate; a test pins it.
- A reconcile/boot pass resolves such a stale pair (terminal decision + closed gate) without operator action, and
  `sofa report`'s human-gate count matches the live questions.
