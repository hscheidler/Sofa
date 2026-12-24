---
schema: 1
id: sofa-wrs5f6xjcfnbvpxk
title: Guard the SQLite connection lifetime and close ordering so per-thread handles
  cannot leak or be used after close
type: chore
created: '2026-12-24T06:45:27Z'
author: sofa
source: null
external_ref: sofa:quality-review:759b3fa247da4571a6fe32b8678707bc
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-memory-concurrency · component ledger · class level
Location: src/diwan/__init__.py:Ledger.connection / Ledger.close / Ledger.__del__
Observed: Per-thread connections are created on demand, untracked, and only the creating thread's handle is closed by close()/__del__.
Expected: Connection handles are tracked and deterministically closed, with an explicit error when closing mid-transaction, and no reliance on __del__ for release.
Evidence: The object-hierarchy observation records `self.local = threading.local()` populated with `self.local.db` only inside `connection()` and cleared by `close()`/`__del__`, 'so the attribute is meaningful only between first connection and close on a given thread'. `test_ledger_max_output_units.py` comments 'the reused connection holds the file until it is closed', confirming the handle pins the file. Threads are used by the controller/sweep paths that share one Ledger instance (test_ledger_wedge_sweep.py constructs one Ledger for the Controller).
Suggested change: Record each `threading.local` connection in a set guarded by a lock, close all on `close()`, refuse close while a transaction is active, and remove `__del__`-based cleanup in favour of explicit close.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: A test that opens a Ledger, performs a call on a second thread, then calls close() and asserts the file can be removed/unlocked and that a later call on the closed Ledger raises a defined error.
Affected paths: src/diwan/__init__.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

`Ledger.local` is a `threading.local()` populated only inside `connection()` and cleared by `close()` / `__del__`. There is no close for connections created on other threads, no tracking of which threads hold handles, and `__del__` runs cleanup from a possibly different thread than the one that opened `self.local.db`. Combined with the per-thread connection design this is a lifetime hazard: a worker thread's connection outlives the Ledger object, can keep the file locked, and `close()` on the creating thread does not release it. `retire_local_attempt`/`settle`/`admit` all reach `self.local.db` through `connection()` so the lifetime assumption is implicit. Fix: track opened connections (or use a connection-per-use context with explicit close for mutating short transactions) and make `close()` deterministically close every thread's handle with a documented error if called while a transaction is open.
Finding key: ledger-threadlocal-lifetime
