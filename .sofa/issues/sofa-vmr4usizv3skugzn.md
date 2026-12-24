---
schema: 1
id: sofa-vmr4usizv3skugzn
title: Thread-local connection and `__del__` lifecycle can leak a primary writer connection
  and leave the ledger open to concurrent writers
type: chore
created: '2026-12-24T06:42:07Z'
author: sofa
source: null
external_ref: sofa:quality-review:c2c7b23bf6cd1d866a2ab355a5541bfc
links:
- type: duplicates
  target: sofa-wrs5f6xjcfnbvpxk
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-access-control · component ledger · component level
Location: src/diwan/__init__.py:Ledger.connection / Ledger.__del__
Observed: Connection ownership is implicit and per-thread; dropping a Ledger does not deterministically release the SQLite handle, and read-then-admit sequences run without holding a transaction, so two processes or threads can pass the budget check on the same spent total.
Expected: Connection lifetime should be explicit (context manager on Ledger or one-shot helper), with a single writer serialized via `BEGIN IMMEDIATE` around the read-check-write of `admit`/`settle`, and `close()` should release every thread's handle or be unnecessary.
Evidence: `Ledger.local = threading.local()`; `close()` / `__del__` clear `self.local.db` only for the calling thread. Smell observation: 'the attribute is meaningful only between first connection and close on a given thread'. Tests explicitly `addCleanup(self.ledger.close)` with the comment 'the reused connection holds the file until it is closed'. `tests/diwan/test_ledger_max_output_units.py:setUp` and others create a Ledger per test and rely on cleanup.
Suggested change: Make `Ledger` a context manager with explicit `close()` closing the connection for all threads or owning one connection per Ledger; wrap `admit` and `settle` in `BEGIN IMMEDIATE` so the budget read and the insert/update are atomic across processes.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: Add a test that opens a Ledger, runs an `admit` while another `Ledger` on the same file has a pending read, and asserts exactly one succeeds at the hard cap; run `python -m unittest tests.diwan` under `sqlite3` WAL and check no leftover `-wal`/`-shm` after cleanup.
Affected paths: src/diwan/__init__.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

`Ledger.local = threading.local()` holds a per-thread SQLite connection that is only opened in `connection()` and cleared by `close()`/`__del__`. Every `Ledger` opened for one operation (as the tests and controller create and drop them) closes only the current thread's handle; a connection opened in another thread, or a `Ledger` whose `__del__` runs after a fork/thread exit, may keep the file open and the WAL lock held. Because the ledger is the authority on spend and admissions, a stale writer connection means a second process can still write while the first believes it owns the database, so the budget/admission checks are not serialized across processes. The classes' methods are also used without a transaction for reads, so a caller can read pool state, then admit, based on stale values; the uniqueness indexes mitigate concurrent runs but not concurrent spend checks.
Finding key: ledger-threadlocal-connection-leak
