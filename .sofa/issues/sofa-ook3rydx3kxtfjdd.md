---
schema: 1
id: sofa-ook3rydx3kxtfjdd
title: Make the corrupt-ledger and read-failure handling a ledger contract with a
  defined error surface, not SQLite message text
type: chore
created: '2026-12-24T06:45:53Z'
author: sofa
source: null
external_ref: sofa:quality-review:3aaa3dddbcf0f041b05a179b111068d0
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-memory-concurrency · component ledger · class level
Location: src/diwan/__init__.py:report / Ledger.__init__
Observed: Corruption is detected by SQLite message text at the sofa report layer, and the ledger exposes no corruption/unreadable-storage error type.
Expected: The ledger validates the file header and raises a named corruption error type that report/dashboard catch by type; the exact SQLite message is not part of the contract.
Evidence: test_report_corrupt_ledger.py asserts exact SQLite message text twice (`assertEqual(str(raised.exception), "file is not a database")`) and notes the corrupt bytes are a hand-crafted 'SQLite format 3' header plus 0xff bytes; the review's test-reliability observations flag both assertions as 'sensitive equality' pinning build-dependent SQLite text. The ledger module defines only Refused/HardLimit/CorrectionLimit and no storage/corruption exception.
Suggested change: Add a `CorruptLedger(Refused)` (or `LedgerError`) exception, validate the SQLite header/`PRAGMA user_version` on open, raise the named type on DatabaseError, and change readers/dashboard to branch on that type instead of message text.
Impact: medium · Effort: s · Confidence: medium
Check/sensor: A diwan-level test that feeds the corrupt header to the ledger reader and asserts a named exception type (not the string), while the sofa tests assert only that the named type causes the unreadable marker.
Affected paths: src/diwan/__init__.py, tests/sofa/test_report_corrupt_ledger.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The corruption behaviour is currently defined only as 'sqlite3.DatabaseError with message file is not a database' in sofa-side tests (test_report_corrupt_ledger.py pins `str(raised.exception) == "file is not a database"`). That is a build-dependent message and it leaves the ledger itself without a single failure contract: a corrupt or foreign file can surface as DatabaseError, OperationalError or a partial result depending on which reader runs. The ledger should define and raise its own error taxonomy for corrupt/unreadable storage (e.g. a `CorruptLedger` subclass of Refused/StorageError) so dashboard/report degradation is decided on type rather than on SQLite text, and attacker-supplied corrupt bytes cannot be mistaken for a valid empty ledger.
Finding key: ledger-corruption-error-contract
