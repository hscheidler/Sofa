---
schema: 1
id: sofa-6nc633ly4lzzibej
title: Centralize ledger state literals and terminal transition writes
type: chore
created: '2026-12-24T06:10:33Z'
author: sofa
source: null
external_ref: sofa:quality-review:b4eeafb1b6e34faf8a45d49a4c8f1f3f
links:
- type: duplicates
  target: sofa-ywliiobku3tsqgaz
attachments: []
---

Work class: refactoring
Quality review: daily · review-state-resources · component ledger · component level
Location: src/diwan/__init__.py:Ledger state literals and cancel/abandon/defer_local_attempt/retire_local_attempt
Observed: State vocabulary and terminal updates are duplicated across methods as raw string literals with no single owner.
Expected: State names and terminal transition rules are defined once and all call sites use that definition, so a state rename or transition change is checked by one edit.
Evidence: `state NOT IN ('done','failed','cancelled')` appears in CONCURRENCY_INDEXES (twice), admit, resume and clear_unreconciled_pause; `state='reserved'` guards appear in cancel, begin_request, defer_local_attempt, retire_local_attempt and complete; cancel/abandon/defer_local_attempt/retire_local_attempt each write `UPDATE runs SET state='failed', report=?, error=COALESCE(?,error), error_class=COALESCE(?,error_class) WHERE id=?` and emit a failed/interrupted event.
Suggested change: Introduce module constants for run/request states, use parameterized predicates, and factor a shared _retire_run(db, run_id, state, reason, error, error_class) helper used by cancel, abandon, defer_local_attempt and retire_local_attempt.
Impact: high · Effort: m · Confidence: medium
Check/sensor: A source check that the state literal set appears only in one module/constant block, plus tests asserting every terminal path emits the expected state and event.
Affected paths: src/diwan/__init__.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Run and request state vocabularies are re-encoded as SQL string literals in every method, and several run-retirement paths repeat the same terminal UPDATE and event emission. Adding or renaming a state requires editing all dispatch points in lockstep, and a missed site silently creates an invariant hole. Define named constants or a transition table and a shared retirement helper.
Finding key: ledger-state-literals
