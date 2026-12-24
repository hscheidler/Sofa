---
schema: 1
id: sofa-m2x4tvab4ac7e2id
title: Add evidence for settle's receipt-replay, pending-request and correction-cap
  invariants
type: chore
created: '2026-12-24T06:28:36Z'
author: sofa
source: null
external_ref: sofa:quality-review:216704187ff9749421c34eb31ecdf6d4
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-test-evidence · component ledger · component level
Location: src/diwan/__init__.py:Ledger.settle
Observed: Replay idempotency is only checked for the reported_cost dimension; pending-request settlement and correction caps are unverified.
Expected: Tests assert that replaying the same receipt with identical tokens/route is a no-op (row unchanged, single event) and that a differing token count refuses; and that Ledger.correction refuses past its cap with CorrectionLimit while recording the event.
Evidence: In-scope settle coverage: test_ledger_max_output_units.py (input/output above booked max, exact boundary), test_ledger_max_input_units.py (input above booked max), test_ledger_reported_cost.py (reported_cost stored, conflicting reported_cost replay refused, invalid reported_cost ValueError). No test replays an identical receipt with the same tokens and route, asserts the pending-request state transition, or exercises Ledger.correction's CorrectionLimit.
Suggested change: Add two small test modules: one replaying identical and token-divergent receipts and asserting the requests row and events count; one driving Ledger.correction to its cap and asserting CorrectionLimit plus the recorded event.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: unittest tests/diwan/test_ledger_settle_replay.py tests/diwan/test_ledger_correction_cap.py
Affected paths: src/diwan/__init__.py, tests/diwan/
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The ledger guarantees that an uncertain request keeps its reservation and that a replayed receipt is idempotent, and it enforces correction caps. Only settle's identity/usage mismatch and reported_cost branches are pinned in scope; the replay of identical tokens/route without reported_cost, the pending-request reconciliation in settle, and the correction cap refusals have no assertions.
Finding key: settle-replay-and-correction-evidence-gap
