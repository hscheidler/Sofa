---
schema: 1
id: sofa-3tze65btaa765g36
title: Pin the ledger file's permissions and trust boundary; a world-writable or symlinked
  ledger path is opened for read-write without checks
type: chore
created: '2026-12-24T06:44:05Z'
author: sofa
source: null
external_ref: sofa:quality-review:75fa66fda20b328aeeaa475fb287594b
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-memory-concurrency · component ledger · class level
Location: src/diwan/__init__.py:Ledger.__init__ / Ledger.connection
Observed: Path is opened twice (probe/migration then per-thread) with no ownership, symlink or mode validation.
Expected: The ledger file is created 0600, existing files are checked for ownership/regularity/symlink before migration, and migration and operation use the same validated target.
Evidence: `Ledger.__init__` opens a probe connection to run the DDL/migration (DROP INDEX/ALTER TABLE/CONCURRENCY_INDEXES per the architecture smell 'online migrations in __init__'), and `connection()` opens a separate per-thread `sqlite3.connect` by the same path with `timeout=30`. No `os.stat`, `os.open` mode, symlink check, or permission check appears in the module; the ledger's tests all use TemporaryDirectory paths so the boundary is never exercised.
Suggested change: Add a path validation helper used before any connection: reject symlinks/non-regular files, create with os.open(..., 0o600) or chmod to 0600, verify owner, and thread the validated path through both the migration connection and connection().
Impact: high · Effort: m · Confidence: medium
Check/sensor: A unit test that creates a pre-existing world-writable ledger or a symlink at the ledger path and asserts Ledger(...) refuses (or hardens the mode) rather than running migrations through it.
Affected paths: src/diwan/__init__.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Ledger.__init__/connection create/open the SQLite file at a caller-supplied path with default umask-derived permissions, no symlink or owner check, and no verification that the path is the intended file. The ledger holds budget limits, reservations and receipts; another local user who can write the file or swap a symlink between the probe connection in __init__ (which runs DDL/migrations) and the per-thread connection used for admission can inject or alter spend records, or cause migrations to run against an attacker-chosen file. This is a TOCTOU shape: the probe/migration connection and the thread-local connection are opened separately by path. Fix: resolve the path, reject symlinks or non-regular files, create with 0600 (and verify mode of an existing file), and reuse one validated path/handle for migration and operation.
Finding key: ledger-path-trust-toctou
