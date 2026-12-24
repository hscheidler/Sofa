---
schema: 1
id: sofa-f37dim42p6o2pwr7
title: Serialize ledger writes explicitly; unbounded sqlite3 timeout and deferred-transaction
  races let concurrent workers read-modify-write the same reservations
type: chore
created: '2026-12-24T06:43:35Z'
author: sofa
source: null
external_ref: sofa:quality-review:8fc30943dd8879c2f7638cda6246e21c
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-memory-concurrency · component ledger · class level
Location: src/diwan/__init__.py:Ledger.connection / Ledger.transaction
Observed: Deferred transactions with a 30s implicit busy timeout and no retry or immediate-lock discipline.
Expected: Mutating ledger transactions acquire the write lock up front, classify and retry SQLITE_BUSY/LOCKED within a bounded policy, and keep budget/pending read-modify-write atomic.
Evidence: Ledger.__init__ and Ledger.connection both pass `timeout=30` to sqlite3.connect (smell observation: 'SQLite `timeout=30` is repeated in the probe connection and per-thread connection'); the module has no BEGIN IMMEDIATE, no retry wrapper, and no busy/locked error handling. The unique concurrency guards are partial indexes (`CONCURRENCY_INDEXES` active_item/active_model) plus Python-side checks in admit/begin_request/settle that run inside ledger transactions. Tests in scope (test_ledger_wedge_sweep.py, test_ledger_max_input_units.py) exercise only single-threaded ledgers.
Suggested change: Replace the bare `with self.connection` usage for mutating paths with an explicit immediate transaction helper (`BEGIN IMMEDIATE`), add a small retry loop around sqlite3.OperationalError for busy/locked, and introduce named module constants for the connection timeout and busy backoff.
Impact: high · Effort: m · Confidence: medium
Check/sensor: A concurrent test spawning N threads that each call Ledger.admit/begin_request/settle against one ledger file and asserting zero unhandled sqlite3.OperationalError 'database is locked' and that spend never exceeds the hard cap.
Affected paths: src/diwan/__init__.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Ledger.connection/transaction rely on sqlite3's implicit deferred transaction and a hard-coded `timeout=30` for lock waiting, with no explicit BEGIN IMMEDIATE or retry/backoff and no busy error classification. Under concurrent workers, a deferred transaction that reads (e.g. the pending-request or spend check in admit/begin_request/settle) and then writes can fail with SQLITE_BUSY/SQLITE_LOCKED that is not retried, and any long-running report or hold scan holds the same lock. Tokens, budget headroom and pending-request uniqueness are enforced by read-then-write sequences inside these transactions, so a busy failure or a mis-scoped transaction turns into either a silent crash or a lost admission decision. Fix: take the write lock up front for mutating transactions (BEGIN IMMEDIATE), wrap busy/locked errors in a bounded retry with jitter, name the 30-second timeout as a constant, and make the read-modify-write budget/pending checks operate under that immediate transaction.
Finding key: ledger-deferred-tx-busy-race
