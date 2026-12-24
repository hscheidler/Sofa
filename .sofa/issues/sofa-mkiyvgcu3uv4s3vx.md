---
schema: 1
id: sofa-mkiyvgcu3uv4s3vx
title: Make interruption and recovery state transitions explicit and crash-safe
type: chore
created: '2026-12-24T06:15:43Z'
author: sofa
source: null
external_ref: sofa:quality-review:1f84fe0a6426208d39fe9b50eb20911f
links:
- type: duplicates
  target: sofa-u3ziftrgz7lfqumt
attachments: []
---

Work class: refactoring
Quality review: daily · review-data-durability · component ledger · class level
Location: src/diwan/__init__.py:Ledger.admit / settle / active_event / recover_ops ...
Observed: State handling is distributed and recovery table ownership is undeclared, leaving crash-recovery correctness coupled to SQL string copies.
Expected: A central state-transition table or methods own valid transitions and recovery persistence, with explicit schema ownership.
Evidence: Smell observations show state literals in CONCURRENCY_INDEXES, admit, resume, cancel, begin_request, complete, published, abandon, and recovery_ops conditionally created/checked before updates; tests exercise interrupted state and pauses (tests/diwan/test_ledger_max_output_units.py, tests/sofa/test_ledger_wedge_sweep.py).
Impact: high · Effort: l · Confidence: medium
Check/sensor: Add a transition matrix test (e.g. reserved -> pending -> settled/interrupted/failed) and crash/restart-model tests; run tests/diwan/test_ledger_max_output_units.py and tests/sofa/test_ledger_wedge_sweep.py.
Affected paths: src/diwan/__init__.py, tests/sofa/test_ledger_wedge_sweep.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Run/request lifecycle states and interruption paths are encoded as raw literals in several methods, and settle/admit mutate recovery_ops that may not exist. Introduce explicit transition helpers and make writes to recovery state conditional on a declared schema, so crash recovery has one matrix and no operation can fail or corrupt progress based on unrelated tables.
Finding key: ledger-state-transition-owner
