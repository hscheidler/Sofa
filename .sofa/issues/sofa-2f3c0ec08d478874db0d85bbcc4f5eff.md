---
schema: 1
id: sofa-2f3c0ec08d478874db0d85bbcc4f5eff
title: Assert every pending guard exits prove_guards with a proof or a drop record
type: task
created: '2026-12-14T10:25:19Z'
author: sofa
source: null
external_ref: sofa:task:sofa-2f3c0ec08d478874db0d85bbcc4f5eff
links:
- type: discovered-from
  target: sofa-pfsqe7pdfghz6x7o
- type: validates
  target: sofa-7259240856657b618e8aec37cefe548f
- type: validates
  target: sofa-1b8612299ab62ee94d9437edf09c65de
attachments: []
---

Add a contract assertion in prove_guards after the loop.
Location: src/sofa/implement.py:684-709, after the per-guard loop.
Mechanism: pure predicate unresolved_pending(proofs, dropped, pending) plus need(...) raising with the orphan case ids, in the style of need() elsewhere in the worker.
What it shows: a pending case that left with neither a proof nor a recorded drop, naming the case.
Runtime cost: one set comparison over guards and pending cases per implementation step, after all mutations already ran; deferred to end of prove_guards so it never masks a drop.
Depends on task A only for the recorded-drop list; land together if cheaper.
