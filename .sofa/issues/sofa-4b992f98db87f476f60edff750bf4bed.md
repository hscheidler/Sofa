---
schema: 1
id: sofa-4b992f98db87f476f60edff750bf4bed
title: Regenerate C4 touchpoint guard record against head _task_texts form
type: task
created: '2026-12-16T02:27:15Z'
author: sofa
source: null
external_ref: sofa:task:sofa-4b992f98db87f476f60edff750bf4bed
links:
- type: parent-child
  target: sofa-6l2hmw5eg7nrp7vo
- type: validates
  target: sofa-0ef9ad3bfa2615354ff18630d0239512
- type: validates
  target: sofa-1991a10c31633a9a7e4ea9b47a2aed24
- type: validates
  target: sofa-d9db93bcef5c17ca35c958bc265ea26d
- type: validates
  target: sofa-944d9b43a06b6858d625eb131fbbdb8d
- type: validates
  target: sofa-5d507a238042a4e33b3781e29b4ed2f8
attachments: []
---

Regenerate C4 guard record for src/sofa/planning.py _task_texts against head 0eb7b68e form. Steps: (1) read stored impl.guard_proofs C4 record; (2) capture verbatim multi-line t.get form from head, leading spaces included; (3) re-declare mutation: old = that verbatim block, new drops `*(t.get('touchpoints') or [])`; (4) repair tests/sofa/test_c4_guard_record_pins_head.py path resolution (recorded error resolves worktree to `.../tests/src/sofa/planning.py`); (5) run prove_guards; (6) record proof=pass detail='the guard case failed under the mutation'. Invariants: src/sofa/planning.py byte-identical; mutation_occurs exact-text src/sofa/implement.py:355-373; stale-old routing unchanged src/sofa/implement.py:908-913, :944-946; record keys unchanged src/sofa/implement.py:899-901, :1259. Falsified if record old not verbatim in head, or C4 case green under mutation.
