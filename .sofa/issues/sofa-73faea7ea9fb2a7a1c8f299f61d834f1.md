---
schema: 1
id: sofa-73faea7ea9fb2a7a1c8f299f61d834f1
title: Add supersede_decision inverse and hook it into Store.close
type: task
created: '2026-12-14T11:42:37Z'
author: sofa
source: null
external_ref: sofa:task:sofa-73faea7ea9fb2a7a1c8f299f61d834f1
links:
- type: parent-child
  target: sofa-vntrm7d4l6cqgln4
- type: validates
  target: sofa-01c689e5fa417309e58d1b7877e130b5
- type: validates
  target: sofa-2aa969b6a3d9fee8cf73994ad86eeb4a
- type: blocks
  target: sofa-b2srgxksoavqv2e6
attachments: []
---

Add `supersede_decision(store, waiter, state="superseded", reason="...", now=None)` to `src/sofa/decisions.py` next to `decide` (decisions.py:62). No-op when `metadata.sofa.decision` is absent or `state != "waiting"`. Else: set state/actor="sofa-close"/answer=reason/at=now, append to `m["decisions"]`, persist waiter metadata (remove `sofa:waiting`), then close the native gate via `store.resolve_gate` only when gate status is `open`. Guard re-entrancy: `Store.close` (storage.py:98) calls it via lazy `from .decisions import supersede_decision` to avoid the decisions.py:7 -> storage import cycle; accept a lock flag so a caller already inside `writer(store)` (planning.py:550/559 path reaching planning.py:697) does not re-take the flock and deadlock. `Store.close` signature stays `(item, reason=None)`; the close reason carries the terminal word (`superseded`/`denied`/`expired`), there is no status parameter. All six close callers inherit: promote.py:457, promote.py:476, planning.py:697, delivery.py:493, delivery.py:679, alarm.py:133, recovery.py:385. Invariant after task: a closed gated waiver has terminal decision, closed gate, no `sofa:waiting`; `decide`/deadline expiry untouched.
